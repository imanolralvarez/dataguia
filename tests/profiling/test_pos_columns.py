"""Column names of the cash registers and billing systems used in Panama.

See ``docs/decisions/0010-sistemas-de-caja.md``. Some get a meaning the model doesn't use on
purpose: a line's cost is not a unit cost, and a tax rate is not money.
"""

import pytest

from dataguia.ingestion.names import to_technical_name
from dataguia.profiling.concepts import find_concept


@pytest.mark.parametrize(
    ("original", "concept"),
    [
        # Loyverse, "Recibos por artículo"
        ("Fecha", "date"),
        ("Número de recibo", "invoice"),
        ("Tipo de recibo", "document_type"),
        ("REF", "code"),
        ("Artículo", "product"),
        ("Cantidad", "quantity"),
        ("Ventas brutas", "gross_sales"),
        ("Descuentos", "discount"),
        ("Ventas netas", "total"),
        ("Costo de los bienes", "line_cost"),
        ("Beneficio bruto", "gross_profit"),
        ("Impuestos", "tax"),
        ("Tienda", "branch"),
        ("Nombre del cajero", "seller"),
        ("Nombre del cliente", "customer"),
        ("Contactos del cliente", "phone"),
        # Loyverse in English
        ("Receipt number", "invoice"),
        ("Gross sales", "gross_sales"),
        ("Net sales", "total"),
        ("Cost of goods", "line_cost"),
        ("Total collected", "total_with_tax"),
        ("Cashier name", "seller"),
        # Loyverse, items export
        ("SKU", "product_code"),
        ("In stock [Minisúper La Brisa]", "stock"),
        ("Low stock [Minisúper La Brisa]", "min_stock"),
        ("Track stock", "flag"),
        ("Sold by weight", "flag"),
        ("Price [Minisúper La Brisa]", "price"),
        ('Tax - "ITBMS"', "flag"),
        # DGI free biller and PAC portals, in words
        ("Fecha de emisión", "date"),
        ("No. de factura", "invoice"),
        ("CUFE", "invoice"),
        ("Descripción", "product"),
        ("Precio unitario", "price"),
        ("Descuento unitario", "discount"),
        ("Precio del ítem", "total"),
        ("Tasa ITBMS", "tax_rate"),
        ("ITBMS", "tax"),
        ("Total del ítem", "total_with_tax"),
        # PAC exports named with the DGI technical sheet's tags
        ("dFechaEm", "date"),
        ("dNroDF", "invoice"),
        ("dCodProd", "product_code"),
        ("dDescProd", "product"),
        ("dCantCodInt", "quantity"),
        ("dPrUnit", "price"),
        ("dPrUnitDesc", "discount"),
        ("dPrItem", "total"),
        ("dTasaITBMS", "tax_rate"),
        ("dValITBMS", "tax"),
        ("dValTotItem", "total_with_tax"),
    ],
)
def test_cash_register_columns(original: str, concept: str) -> None:
    found = find_concept(to_technical_name(original))
    assert found is not None
    assert found.name == concept
