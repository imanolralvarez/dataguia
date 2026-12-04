"""The agent in the review screen: it shows its plan, studies and recommends."""

import streamlit as st

from dataguia.agent.models import AgentRun, Evidence, Recommendation, finding_key
from dataguia.api.client import ApiClient, ApiError
from dataguia.modeling.decisions import Diagnosis
from dataguia.modeling.review_models import Review
from dataguia.settings import Locale, get_settings
from dataguia.validation import FixId
from texts import error_text, finding_text, plain, provider_name, t, table_name

_FIXES = frozenset(fix.value for fix in FixId)


class Assistant:
    """Keeps the plan and the recommendations of this session."""

    def __init__(self, client: ApiClient, company: str, review: Review) -> None:
        self._client = client
        self._company = company
        self._review = review
        self._prefix = f"agent_{company}_{st.session_state.locale}"

    @property
    def _run(self) -> AgentRun | None:
        run: AgentRun | None = st.session_state.get(f"{self._prefix}_run")
        return run

    @property
    def _results(self) -> dict[str, Recommendation]:
        results: dict[str, Recommendation] = st.session_state.setdefault(
            f"{self._prefix}_results", {}
        )
        return results

    # ------------------------------------------------------------ panel

    def draw(self) -> None:
        """Draw the panel. The AI is only contacted when the user opens it."""
        if get_settings().demo.enabled:
            return  # The public demo has no AI: nothing to offer.
        panel = st.expander(t("agent.title"), key=f"{self._prefix}_panel", on_change="rerun")
        if not panel.open:
            return
        with panel:
            status = self._client.ai_status()
            if not status.agent:
                st.info(t("agent.off") if status.ready else t(f"errors.ai_{status.problem}"))
                return
            st.write(t("agent.help"))
            privacy = "agent.privacy" if status.local else "agent.privacy_remote"
            provider = provider_name(status.provider)
            st.caption(t(privacy, model=plain(status.model), provider=provider))
            if self._run is None:
                self._draw_start()
            else:
                self._draw_plan(self._run)

    def _draw_start(self) -> None:
        if not st.button(t("agent.make_plan"), key="agent_plan", type="primary"):
            return
        try:
            with st.spinner(t("agent.planning")):
                run = self._client.agent_plan(self._company, Locale(st.session_state.locale))
        except ApiError as error:
            st.error(error_text(error))
            return
        st.session_state[f"{self._prefix}_run"] = run
        st.rerun()

    def _draw_plan(self, run: AgentRun) -> None:
        pending = [item for item in run.items if item.key not in self._results]
        if not run.items:
            st.caption(t("agent.nothing"))
        for item in run.items:
            icon = "✅" if item.key in self._results else "▫️"
            steps = ", ".join(t(f"agent_steps.{step}") for step in item.steps)
            st.write(f"{icon} **{self._problem(item.key, item.problem)}**: {steps}")
            st.caption(plain(item.why))
        if run.left_out:
            st.caption(t("agent.left_out", count=run.left_out))
        buttons = st.container(horizontal=True)
        # Pressing it while the loop below runs interrupts the loop.
        if buttons.button(t("agent.stop" if pending else "agent.close"), key="agent_stop"):
            self._forget(run)
        if pending and buttons.button(t("agent.start"), key="agent_start", type="primary"):
            self._study(run, [item.key for item in pending])

    def _study(self, run: AgentRun, keys: list[str]) -> None:
        progress = st.progress(0.0, text=t("agent.studying", done=0, total=len(keys)))
        for done, key in enumerate(keys, start=1):
            try:
                self._results[key] = self._client.agent_ask(self._company, run.id, key)
            except ApiError as error:
                st.error(error_text(error))
                return
            text = t("agent.studying", done=done, total=len(keys))
            progress.progress(done / len(keys), text=text)
        st.rerun()

    def _forget(self, run: AgentRun) -> None:
        try:
            self._client.agent_stop(self._company, run.id)
        except ApiError as error:
            # The server may have forgotten it already.
            if error.code != "not_found":
                st.error(error_text(error))
                return
        st.session_state.pop(f"{self._prefix}_run", None)
        st.rerun()

    def _problem(self, key: str, problem: str) -> str:
        """Title of the question, with the names the user knows."""
        for table in self._review.tables:
            for card in table.cards:
                if finding_key(table.table_id, card.finding.id) == key:
                    title = finding_text(card.finding, "title")
                    return f"{table_name(table.table_name)}: {title}"
        return t("review.relation_question")

    # ------------------------------------------------------------ recommendation

    def draw_recommendation(self, key: str, table: Diagnosis | None = None) -> None:
        """Show what the agent suggests about a question, if it studied it."""
        result = self._results.get(key)
        if result is None:
            return
        with st.container(border=True):
            st.write(f"💡 **{t('agent.recommends', choice=_choice_text(result.choice))}**")
            if result.reason:
                # The model wrote it, so it is escaped like any other data.
                st.write(plain(result.reason))
            if result.note:
                st.caption(t(f"agent_notes.{result.note}"))
            names = (
                {c.technical: c.original or c.technical for c in table.column_names}
                if table
                else {}
            )
            for item in result.evidence:
                st.caption(f"• {_evidence_text(item, names)}")


def _choice_text(choice: str) -> str:
    return t(f"groups.{choice}" if choice in _FIXES else f"agent_choices.{choice}")


def _evidence_text(item: Evidence, names: dict[str, str]) -> str:
    params: dict[str, object] = dict(item.params)
    if "option" in params:
        params["option"] = t(f"groups.{params['option']}")
    if "column" in params:
        column = str(params["column"])
        params["column"] = plain(names.get(column, column))
    return t(f"agent_evidence.{item.code}", **params)
