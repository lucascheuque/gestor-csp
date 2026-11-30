from io import BytesIO
import pandas as pd
import requests
from src.data import normalize, empty, COLS, SHEETS, NUM, DATES
from src.ids import next_id

# Columnas que requieren ID auto-generado si faltan
ID_PREFIX = {
    'ventas': 'VEN',
    'compras': 'COM',
    'ingredientes': 'ING',
    'proveedores': 'PROV',
    'recetas': 'REC',
}

# Hojas esperadas en el Excel de entrada (una por módulo)
EXPECTED_SHEETS = {
    'ventas': 'Ventas',
    'compras': 'Compras',
    'ingredientes': 'Ingredientes',
    'proveedores': 'Proveedores',
    'recetas': 'Recetas',
}


def load_excel_by_module(raw: bytes) -> dict:
    """Lee un Excel con una hoja por módulo y normaliza cada una.
    
    Retorna un dict {modulo: DataFrame} listo para guardar en Supabase.
    """
    book = pd.ExcelFile(BytesIO(raw))
    result = {}
    for kind, sheet_name in EXPECTED_SHEETS.items():
        if sheet_name not in book.sheet_names:
            continue
        df = pd.read_excel(book, sheet_name=sheet_name, dtype=str)
        df = normalize_excel(df, kind)
        result[kind] = df
    if not result:
        raise ValueError('No se encontraron hojas válidas (Ventas, Compras, Ingredientes, Proveedores, Recetas).')
    return result


def normalize_excel(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Normaliza un DataFrame de una hoja de Excel con validaciones de negocio."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how='all')

    # Columnas requeridas por módulo (versión simplificada para entrada manual)
    required_cols = {
        'ventas': ['fecha', 'tipo_venta', 'nombre_producto', 'cantidad', 'monto_venta', 'medio_pago'],
        'compras': ['num_boleta', 'rut_proveedor', 'fecha_emision', 'cod_ingrediente', 'cantidad_pedida', 'cantidad_recibida', 'precio_unitario'],
        'ingredientes': ['cod_ingrediente', 'nombre_ingrediente', 'stock_actual', 'unidad', 'stock_minimo', 'disponible', 'preparable'],
        'proveedores': ['rut_proveedor', 'nombre', 'disponible'],
        'recetas': ['cod_receta', 'nombre_receta', 'cod_ingrediente', 'cantidad', 'unidad'],
    }

    missing = set(required_cols[kind]) - set(df.columns)
    if missing:
        raise ValueError(f'{kind}: faltan columnas {", ".join(sorted(missing))}')

    # Validar numéricos no negativos
    numeric_cols = {
        'ventas': ['cantidad', 'monto_venta'],
        'compras': ['cantidad_pedida', 'cantidad_recibida', 'precio_unitario'],
        'ingredientes': ['stock_actual', 'stock_minimo'],
        'recetas': ['cantidad'],
        'proveedores': [],
    }
    for c in numeric_cols[kind]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce')
            if df[c].isna().any():
                raise ValueError(f'{kind}: {c} debe ser numérico')
            if (df[c] < 0).any():
                raise ValueError(f'{kind}: {c} no puede ser negativo')

    # Validar fechas
    date_cols = {'ventas': 'fecha', 'compras': 'fecha_emision'}
    if kind in date_cols:
        c = date_cols[kind]
        df[c] = pd.to_datetime(df[c], errors='coerce').dt.normalize()
        if df[c].isna().any():
            raise ValueError(f'{kind}: fecha inválida en columna {c}')

    # Rellenar strings vacíos
    for c in df.columns:
        if c not in numeric_cols[kind] and c != date_cols.get(kind):
            df[c] = df[c].fillna('').astype(str).str.strip()

    # Validar obligatorios
    obligatory = {
        'ventas': ['nombre_producto', 'tipo_venta', 'medio_pago'],
        'compras': ['num_boleta', 'rut_proveedor', 'cod_ingrediente'],
        'ingredientes': ['cod_ingrediente', 'nombre_ingrediente', 'unidad'],
        'recetas': ['cod_receta', 'nombre_receta', 'cod_ingrediente', 'unidad'],
        'proveedores': ['rut_proveedor', 'nombre'],
    }
    for c in obligatory[kind]:
        if c in df.columns and df[c].eq('').any():
            raise ValueError(f'{kind}: {c} es obligatorio')

    # Validar tipo_venta
    if kind == 'ventas':
        if not df['tipo_venta'].str.upper().isin(['PLATO', 'PRODUCTO']).all():
            raise ValueError('ventas: tipo_venta debe ser PLATO o PRODUCTO')

    # Validar disponible / preparable (S/N)
    if kind == 'ingredientes':
        for c in ['disponible', 'preparable']:
            if c in df.columns:
                vals = df[c].str.upper()
                if not vals.isin(['S', 'N', 'SI', 'NO', 'SÍ', 'TRUE', 'FALSE', '1', '0']).all():
                    raise ValueError(f'ingredientes: {c} debe ser S o N')
        if df['cod_ingrediente'].duplicated().any():
            raise ValueError('ingredientes: códigos repetidos')

    if kind == 'proveedores':
        if df['rut_proveedor'].duplicated().any():
            raise ValueError('proveedores: RUTs repetidos')
        vals = df['disponible'].str.upper()
        if not vals.isin(['S', 'N', 'SI', 'NO', 'SÍ', 'TRUE', 'FALSE', '1', '0']).all():
            raise ValueError('proveedores: disponible debe ser S o N')

    if kind == 'recetas':
        if df['cod_receta'].duplicated().any():
            raise ValueError('recetas: códigos de receta repetidos')

    # Generar IDs auto si faltan
    prefix = ID_PREFIX.get(kind)
    if prefix:
        id_col = 'cod_venta' if kind == 'ventas' else 'num_boleta' if kind == 'compras' else 'cod_ingrediente' if kind == 'ingredientes' else 'rut_proveedor' if kind == 'proveedores' else 'cod_receta'
        if id_col in df.columns:
            existing = df[id_col].tolist()
            for i in range(len(df)):
                if not str(df.loc[i, id_col]).strip():
                    df.loc[i, id_col] = next_id(prefix, existing)
                    existing.append(df.loc[i, id_col])

    return df


def save_to_supabase(data: dict, url: str, key: str, token: str) -> dict:
    """Guarda los datos importados en Supabase usando REST API.
    
    Retorna un dict con resumen de lo guardado por tabla.
    """
    summary = {}
    headers = {
        'apikey': key,
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
        'Prefer': 'resolution=merge-duplicates',
    }

    # Orden de inserción por dependencias de FK
    order = ['proveedores', 'unidades_medida', 'ingredientes', 'recetas', 'detalle_receta', 'boletas', 'detalle_boleta', 'ventas', 'detalle_venta']

    for kind in order:
        if kind not in data:
            continue
        df = data[kind]
        if df.empty:
            summary[kind] = 0
            continue

        table_map = {
            'proveedores': 'proveedores',
            'ingredientes': 'ingredientes',
            'recetas': 'recetas',
            'boletas': 'boletas',
            'ventas': 'ventas',
        }
        table = table_map.get(kind)
        if not table:
            continue

        rows = df.to_dict('records')
        inserted = 0
        for row in rows:
            # Limpiar NaN
            clean = {k: (v if pd.notna(v) else None) for k, v in row.items()}
            try:
                r = requests.post(
                    f'{url.rstrip("/")}/rest/v1/{table}',
                    headers=headers,
                    json=clean,
                    timeout=20,
                )
                if r.status_code in (200, 201):
                    inserted += 1
            except Exception:
                pass
        summary[kind] = inserted

    return summary


def preview_dataframe(df: pd.DataFrame, max_rows: int = 10) -> pd.DataFrame:
    """Devuelve una vista previa limitada del DataFrame."""
    return df.head(max_rows)
