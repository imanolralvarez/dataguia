"""Everything the SQL Guard accepts. What isn't here is forbidden.

Functions are harmless calculations: none reads files, settings or the network, and none
can create huge values from small ones (that is why ``repeat`` or ``range`` are missing).
"""

from sqlglot import exp

STRUCTURE: frozenset[type] = frozenset(
    {
        # queries
        exp.Select,
        exp.Union,
        exp.Except,
        exp.Intersect,
        exp.Subquery,
        exp.With,
        exp.CTE,
        exp.From,
        exp.Join,
        exp.Where,
        exp.Group,
        exp.Having,
        exp.Order,
        exp.Ordered,
        exp.Limit,
        exp.Offset,
        exp.Distinct,
        exp.Window,
        exp.WindowSpec,
        exp.Exists,
        # names and values
        exp.Table,
        exp.TableAlias,
        exp.Alias,
        exp.Column,
        exp.Identifier,
        exp.Literal,
        exp.Boolean,
        exp.Null,
        exp.Star,
        exp.Var,
        exp.DataType,
        exp.DataTypeParam,
        exp.Interval,
        exp.Paren,
        exp.Tuple,
        # operators
        exp.And,
        exp.Or,
        exp.Not,
        exp.EQ,
        exp.NEQ,
        exp.GT,
        exp.GTE,
        exp.LT,
        exp.LTE,
        exp.Is,
        exp.NullSafeEQ,
        exp.NullSafeNEQ,
        exp.In,
        exp.Between,
        exp.Like,
        exp.ILike,
        exp.Escape,
        exp.Add,
        exp.Sub,
        exp.Mul,
        exp.Div,
        exp.IntDiv,
        exp.Mod,
        exp.Neg,
        exp.DPipe,
    }
)

FUNCTIONS: frozenset[type] = frozenset(
    {
        # conditions and types
        exp.Case,
        exp.If,
        exp.Coalesce,
        exp.Nullif,
        exp.Greatest,
        exp.Least,
        exp.Cast,
        exp.TryCast,
        # text
        exp.Concat,
        exp.Left,
        exp.Right,
        exp.Length,
        exp.Lower,
        exp.Upper,
        exp.Trim,
        exp.Substring,
        exp.Replace,
        exp.RegexpExtract,
        exp.RegexpFullMatch,
        exp.RegexpReplace,
        exp.RegexpLike,
        # numbers
        exp.Abs,
        exp.Ceil,
        exp.Floor,
        exp.Round,
        # dates
        exp.Year,
        exp.Month,
        exp.Day,
        exp.Quarter,
        exp.Extract,
        exp.DateTrunc,
        exp.TimestampTrunc,
        exp.DateDiff,
        exp.DateFromParts,
        exp.CurrentDate,
        # totals
        exp.Count,
        exp.Sum,
        exp.Avg,
        exp.Min,
        exp.Max,
        exp.Median,
        exp.Stddev,
        # rankings
        exp.RowNumber,
        exp.Rank,
        exp.DenseRank,
        exp.Lag,
        exp.Lead,
        exp.FirstValue,
        exp.LastValue,
    }
)

# Functions that sqlglot doesn't know and keeps by name.
NAMED_FUNCTIONS = frozenset({"try_strptime", "strip_accents"})
