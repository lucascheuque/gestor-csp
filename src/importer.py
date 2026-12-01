from io import BytesIO
import pandas as pd
import requests
from src.ids import next_id
print("!!! IMPORTER NUEVO CARGADO !!!")

ID_PREFIX = {
    'ventas': 'VEN',
    'compras': 'COM',
    'ingredientes': 'ING',
    'proveedores': 'PROV',
    'recetas': 'REC',
}

EXPECTED_SHEETS = {
    'ventas': 'Entrada_Ventas',
    'compras': 'Entrada_Compras_Gastos',
    'ingredientes': 'Catálogo_Ingredientes',
    'proveedores': 'Proveedores',
    'recetas': 'Recetas_Cocina',
}


def _to_bool(val, default=True) -> bool:
    s = str(val).strip().upper()
    if s in ('S', 'SI', 'SÍ', 'TRUE', '1', 'ACTIVO', 'DISPONIBLE'):
        return True
    if s in ('N', 'NO', 'FALSE', '0', 'INACTIVO', 'NO DISPONIBLE'):
        return False
    return default


def _to_dim_id(dt_val) -> int:
    ts = pd.to_datetime(dt_val)
    return int(ts.strftime('%Y%m%d'))


def _read_sheet_smart(book: pd.ExcelFile, sheet_name: str, expected_cols: list[str]) -> pd.DataFrame:
    """Lee una hoja probando primero fila 4 (header=3) y luego fila 1 (header=0)."""
    for hdr in (3, 0):
        df = pd.read_excel(book, sheet_name=sheet_name, header=hdr, dtype=str)
        df = df.dropna(how='all')
        cols_clean = {str(c).strip() for c in df.columns}
        if any(col in cols_clean for col in expected_cols):
            return df
    return pd.read_excel(book, sheet_name=sheet_name, header=3, dtype=str)


def load_excel_by_module(raw: bytes) -> dict:
    """Lee un Excel con una hoja por módulo y normaliza cada una."""
    book = pd.ExcelFile(BytesIO(raw))
    result = {}

    base_expected = {
        'ventas': ['fecha', 'nombre_producto', 'cantidad', 'monto_venta'],
        'compras': ['num_boleta', 'rut_proveedor', 'fecha_emision', 'cod_ingrediente'],
        'ingredientes': ['cod_ingrediente', 'nombre_ingrediente', 'stock_actual'],
        'proveedores': ['rut_proveedor', 'nombre', 'disponible'],
        'recetas': ['cod_receta', 'nombre_receta', 'cod_ingrediente', 'cantidad'],
    }

    for kind, sheet_name in EXPECTED_SHEETS.items():
        if sheet_name not in book.sheet_names:
            continue
        df = _read_sheet_smart(book, sheet_name, base_expected[kind])
        df = normalize_excel(df, kind)
        result[kind] = df

    if not result:
        raise ValueError(
            'No se encontraron hojas válidas (Entrada_Ventas, Entrada_Compras_Gastos, Catálogo_Ingredientes, Proveedores, Recetas_Cocina).'
        )
    return result


def normalize_excel(df: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Normaliza un DataFrame de una hoja de Excel con validaciones de negocio."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how='all').reset_index(drop=True)

    # Quitar filas de totales si existen en la planilla
    first_col = df.columns[0] if len(df.columns) > 0 else None
    if first_col:
        df = df[~df[first_col].astype(str).str.strip().str.upper().isin(['TOTAL', 'TOTALES', 'NAN', 'NONE'])].reset_index(drop=True)

    if kind in ('ingredientes', 'recetas') and 'cod_unidad' not in df.columns and 'unidad' in df.columns:
        df['cod_unidad'] = df['unidad']

    required_cols = {
        'ventas': ['fecha', 'tipo_venta', 'nombre_producto', 'cantidad', 'monto_venta', 'medio_pago'],
        'compras': ['num_boleta', 'rut_proveedor', 'fecha_emision', 'cod_ingrediente', 'cantidad_pedida', 'cantidad_recibida', 'precio_unitario'],
        'ingredientes': ['cod_ingrediente', 'nombre_ingrediente', 'stock_actual', 'cod_unidad', 'stock_minimo', 'disponible', 'preparable'],
        'proveedores': ['rut_proveedor', 'nombre', 'disponible'],
        'recetas': ['cod_receta', 'nombre_receta', 'cod_ingrediente', 'cantidad', 'cod_unidad'],
    }

    missing = set(required_cols[kind]) - set(df.columns)
    if missing:
        raise ValueError(f'{kind}: faltan columnas {", ".join(sorted(missing))}')

    numeric_cols = {
        'ventas': ['cantidad', 'monto_venta'],
        'compras': ['cantidad_pedida', 'cantidad_recibida', 'precio_unitario'],
        'ingredientes': ['stock_actual', 'stock_minimo'],
        'recetas': ['cantidad'],
        'proveedores': [],
    }
    for c in numeric_cols[kind]:
        df[c] = pd.to_numeric(df[c], errors='coerce')
        if df[c].isna().any():
            raise ValueError(f'{kind}: {c} debe ser numérico')
        if (df[c] < 0).any():
            raise ValueError(f'{kind}: {c} no puede ser negativo')

    date_cols = {'ventas': 'fecha', 'compras': 'fecha_emision'}
    if kind in date_cols:
        c = date_cols[kind]
        df[c] = pd.to_datetime(df[c], errors='coerce').dt.normalize()
        if df[c].isna().any():
            raise ValueError(f'{kind}: fecha inválida en columna {c}')

    for c in df.columns:
        if c not in numeric_cols[kind] and c != date_cols.get(kind):
            df[c] = df[c].fillna('').astype(str).str.strip()

    obligatory = {
        'ventas': ['nombre_producto', 'tipo_venta', 'medio_pago'],
        'compras': ['num_boleta', 'rut_proveedor', 'cod_ingrediente'],
        'ingredientes': ['cod_ingrediente', 'nombre_ingrediente', 'cod_unidad'],
        'recetas': ['cod_receta', 'nombre_receta', 'cod_ingrediente', 'cod_unidad'],
        'proveedores': ['rut_proveedor', 'nombre'],
    }
    for c in obligatory[kind]:
        if df[c].eq('').any():
            raise ValueError(f'{kind}: {c} es obligatorio')

    if kind == 'ventas':
        df['tipo_venta'] = df['tipo_venta'].str.upper()
        if not df['tipo_venta'].isin(['PLATO', 'PRODUCTO']).all():
            raise ValueError('ventas: tipo_venta debe ser PLATO o PRODUCTO')
        if 'estado' not in df.columns or df['estado'].eq('').all():
            df['estado'] = 'COMPLETADA'
        else:
            df['estado'] = df['estado'].replace('', 'COMPLETADA').str.upper()

    if kind == 'compras':
        if 'estado_pago' not in df.columns or df['estado_pago'].eq('').all():
            df['estado_pago'] = 'PAGADO'
        else:
            df['estado_pago'] = df['estado_pago'].replace('', 'PAGADO').str.upper()
        if 'estado_recepcion' not in df.columns or df['estado_recepcion'].eq('').all():
            df['estado_recepcion'] = 'RECIBIDO'
        else:
            df['estado_recepcion'] = df['estado_recepcion'].replace('', 'RECIBIDO').str.upper()

    if kind == 'ingredientes':
        for c in ['disponible', 'preparable']:
            vals = df[c].str.upper()
            if not vals.isin(['S', 'N', 'SI', 'NO', 'SÍ', 'TRUE', 'FALSE', '1', '0']).all():
                raise ValueError(f'ingredientes: {c} debe ser S o N')
        df['cod_unidad'] = df['cod_unidad'].str.upper()
        if df['cod_ingrediente'].duplicated().any():
            raise ValueError('ingredientes: códigos repetidos')

    if kind == 'proveedores':
        if df['rut_proveedor'].duplicated().any():
            raise ValueError('proveedores: RUTs repetidos')
        vals = df['disponible'].str.upper()
        if not vals.isin(['S', 'N', 'SI', 'NO', 'SÍ', 'TRUE', 'FALSE', '1', '0']).all():
            raise ValueError('proveedores: disponible debe ser S o N')

    if kind == 'recetas':
        df['cod_unidad'] = df['cod_unidad'].str.upper()
        if 'rendimiento_porciones' not in df.columns or df['rendimiento_porciones'].eq('').all():
            df['rendimiento_porciones'] = 1
        else:
            df['rendimiento_porciones'] = pd.to_numeric(df['rendimiento_porciones'], errors='coerce').fillna(1).astype(int)
        if 'cod_unidad_rendimiento' not in df.columns or df['cod_unidad_rendimiento'].eq('').all():
            df['cod_unidad_rendimiento'] = 'UN'
        else:
            df['cod_unidad_rendimiento'] = df['cod_unidad_rendimiento'].str.upper()

    id_col_map = {
        'ventas': 'cod_venta',
        'compras': 'num_boleta',
        'ingredientes': 'cod_ingrediente',
        'proveedores': 'rut_proveedor',
    }
    id_col = id_col_map.get(kind)
    prefix = ID_PREFIX.get(kind)
    if id_col and prefix:
        if id_col not in df.columns:
            df[id_col] = ''
        existing = [x for x in df[id_col].tolist() if str(x).strip()]
        for i in range(len(df)):
            if not str(df.loc[i, id_col]).strip():
                new_val = next_id(prefix, existing)
                df.loc[i, id_col] = new_val
                existing.append(new_val)

    return df


def _post_rows(url: str, key: str, token: str, table: str, rows: list, on_conflict: str | None = None) -> int:
    if not rows:
        return 0
    prefer = 'resolution=merge-duplicates,return=minimal'
    endpoint = f'{url.rstrip("/")}/rest/v1/{table}'
    params = {'on_conflict': on_conflict} if on_conflict else None
    headers = {
        'apikey': key,
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
        'Prefer': prefer,
    }
    r = requests.post(endpoint, headers=headers, params=params, json=rows, timeout=25)
    if not r.ok:
        raise RuntimeError(f'Error al guardar en {table} (HTTP {r.status_code}): {r.text}')
    return len(rows)


def save_to_supabase(data: dict, url: str, key: str, token: str, default_rut_usuario: str = 'SYSTEM') -> dict:
    """Guarda los datos importados en Supabase respetando dependencias del esquema."""
    summary = {}

    if 'proveedores' in data and not data['proveedores'].empty:
        prov_rows = [
            {
                'rut_proveedor': r['rut_proveedor'],
                'nombre': r['nombre'],
                'telefono': r.get('telefono') or None,
                'direccion': r.get('direccion') or None,
                'email': r.get('email') or None,
                'disponible': _to_bool(r.get('disponible'), True),
            }
            for _, r in data['proveedores'].iterrows()
        ]
        summary['proveedores'] = _post_rows(url, key, token, 'proveedores', prov_rows, 'rut_proveedor')

    if 'ingredientes' in data and not data['ingredientes'].empty:
        ing_rows = [
            {
                'cod_ingrediente': r['cod_ingrediente'],
                'nombre_ingrediente': r['nombre_ingrediente'],
                'stock_actual': float(r['stock_actual']),
                'cod_unidad': r['cod_unidad'],
                'stock_minimo': float(r['stock_minimo']),
                'disponible': _to_bool(r.get('disponible'), True),
                'preparable': _to_bool(r.get('preparable'), False),
            }
            for _, r in data['ingredientes'].iterrows()
        ]
        summary['ingredientes'] = _post_rows(url, key, token, 'ingredientes', ing_rows, 'cod_ingrediente')

    if 'recetas' in data and not data['recetas'].empty:
        df_rec = data['recetas']
        rec_cab = df_rec.drop_duplicates('cod_receta')
        rec_rows = [
            {
                'cod_receta': r['cod_receta'],
                'nombre_receta': r['nombre_receta'],
                'rendimiento_porciones': int(r.get('rendimiento_porciones', 1)),
                'cod_unidad_rendimiento': r.get('cod_unidad_rendimiento') or 'UN',
            }
            for _, r in rec_cab.iterrows()
        ]
        summary['recetas'] = _post_rows(url, key, token, 'recetas', rec_rows, 'cod_receta')

        det_rec_rows = [
            {
                'cod_receta': r['cod_receta'],
                'cod_ingrediente': r['cod_ingrediente'],
                'cantidad': float(r['cantidad']),
                'cod_unidad': r['cod_unidad'],
            }
            for _, r in df_rec.iterrows()
        ]
        summary['detalle_receta'] = _post_rows(url, key, token, 'detalle_receta', det_rec_rows)

    if 'compras' in data and not data['compras'].empty:
        df_comp = data['compras'].copy()
        df_comp['subtotal'] = df_comp['cantidad_recibida'].astype(float) * df_comp['precio_unitario'].astype(float)
        boleta_rows = []
        for num_boleta, grp in df_comp.groupby('num_boleta', sort=False):
            first = grp.iloc[0]
            total_calc = float(first['total']) if 'total' in df_comp.columns and pd.notna(first.get('total')) and float(first.get('total', 0)) > 0 else float(grp['subtotal'].sum())
            fecha_pago_val = first.get('fecha_pago')
            fecha_pago_str = pd.to_datetime(fecha_pago_val).strftime('%Y-%m-%d') if pd.notna(fecha_pago_val) and str(fecha_pago_val).strip() else None
            boleta_rows.append({
                'num_boleta': str(num_boleta),
                'rut_proveedor': str(first['rut_proveedor']),
                'dim_id': _to_dim_id(first['fecha_emision']),
                'fecha_emision': pd.to_datetime(first['fecha_emision']).strftime('%Y-%m-%d'),
                'fecha_pago': fecha_pago_str,
                'estado_pago': str(first.get('estado_pago') or 'PAGADO'),
                'estado_recepcion': str(first.get('estado_recepcion') or 'RECIBIDO'),
                'total': total_calc,
                'medio_pago': str(first.get('medio_pago') or '') or None,
                'observacion_general': str(first.get('observacion_general') or '') or None,
            })
        summary['boletas'] = _post_rows(url, key, token, 'boletas', boleta_rows, 'num_boleta')

        det_bol_rows = [
            {
                'num_boleta': str(r['num_boleta']),
                'cod_ingrediente': str(r['cod_ingrediente']),
                'cantidad_pedida': float(r['cantidad_pedida']),
                'cantidad_recibida': float(r['cantidad_recibida']),
                'precio_unitario': float(r['precio_unitario']),
                'subtotal': float(r['subtotal']),
                'observacion_detalle': str(r.get('observacion_detalle') or r.get('observacion') or '') or None,
            }
            for _, r in df_comp.iterrows()
        ]
        summary['detalle_boleta'] = _post_rows(url, key, token, 'detalle_boleta', det_bol_rows)

    if 'ventas' in data and not data['ventas'].empty:
        df_ven = data['ventas'].copy()
        existing_codes = [x for x in df_ven.get('cod_venta', pd.Series(dtype=str)).tolist() if str(x).strip()]
        for i in range(len(df_ven)):
            if 'cod_venta' not in df_ven.columns or not str(df_ven.loc[i, 'cod_venta']).strip():
                code = next_id('VEN', existing_codes)
                df_ven.loc[i, 'cod_venta'] = code
                existing_codes.append(code)

        venta_rows = []
        for cod_venta, grp in df_ven.groupby('cod_venta', sort=False):
            first = grp.iloc[0]
            rut_u = str(first.get('rut_usuario') or default_rut_usuario).strip() or default_rut_usuario
            venta_rows.append({
                'cod_venta': str(cod_venta),
                'dim_id': _to_dim_id(first['fecha']),
                'rut_usuario': rut_u,
                'fecha': pd.to_datetime(first['fecha']).strftime('%Y-%m-%d'),
                'tipo_venta': str(first['tipo_venta']),
                'medio_pago': str(first.get('medio_pago') or '') or None,
                'origen': str(first.get('origen') or '') or None,
                'total': float(grp['monto_venta'].sum()),
                'estado': str(first.get('estado') or 'COMPLETADA'),
            })
        summary['ventas'] = _post_rows(url, key, token, 'ventas', venta_rows, 'cod_venta')

        det_ven_rows = []
        for _, r in df_ven.iterrows():
            es_plato = str(r['tipo_venta']).upper() == 'PLATO'
            cod_rec = str(r.get('cod_receta') or '').strip() or None
            cod_ing = str(r.get('cod_ingrediente') or '').strip() or None
            if not es_plato and cod_rec:
                cod_rec = None
            if es_plato and cod_ing:
                cod_ing = None
            det_ven_rows.append({
                'cod_venta': str(r['cod_venta']),
                'tipo_item': str(r['tipo_venta']),
                'cod_receta': cod_rec,
                'cod_ingrediente': cod_ing,
                'cantidad': int(float(r['cantidad'])),
                'monto_linea': float(r['monto_venta']),
            })
        summary['detalle_venta'] = _post_rows(url, key, token, 'detalle_venta', det_ven_rows)

    return summary


def preview_dataframe(df: pd.DataFrame, max_rows: int = 10) -> pd.DataFrame:
    """Devuelve una vista previa limitada del DataFrame."""
    return df.head(max_rows)