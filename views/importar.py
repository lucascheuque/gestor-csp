import streamlit as st
import pandas as pd
from src.importer import load_excel_by_module, save_to_supabase, preview_dataframe, EXPECTED_SHEETS
from src.auth import require_auth, is_supabase_configured, get_access_token
from src.data import workbook, sales_file, normalize, COLS
from src.ui import heading, cards

def render():
    require_auth()
    heading('Importación de datos', 'Reutiliza datos de FUDO y la planilla del grupo 12, sin volver a digitar ventas.')

    cards([('01 · Exporta', 'FUDO', 'Descarga los datos existentes.', '', 'doc'), ('02 · Importa', 'Excel / CSV', 'Selecciona y valida las columnas.', '', 'stock'), ('03 · Analiza', 'KPI', 'Consulta el dashboard con los datos cargados.', '', 'chart')])
    with st.expander('Columnas requeridas por hoja', expanded=False):
        req = {
            'Ventas': 'fecha, tipo_venta (PLATO/PRODUCTO), nombre_producto, cantidad, monto_venta, medio_pago, origen',
            'Compras': 'num_boleta, rut_proveedor, fecha_emision, cod_ingrediente, cantidad_pedida, cantidad_recibida, precio_unitario, observacion',
            'Ingredientes': 'cod_ingrediente, nombre_ingrediente, stock_actual, unidad, stock_minimo, disponible (S/N), preparable (S/N)',
            'Proveedores': 'rut_proveedor, nombre, telefono, direccion, email, disponible (S/N)',
            'Recetas': 'cod_receta, nombre_receta, cod_ingrediente, cantidad, unidad',
        }
        for hoja, cols in req.items():
            st.markdown(f'**{hoja}:** {cols}')

    formato = st.radio('Formato de entrada', ['Planilla original / ventas FUDO', 'Planilla de carga Supabase (Franco)'], key='csp_import_format')
    uploaded = st.file_uploader('Seleccionar archivo Excel o CSV', type=['xlsx', 'csv'] if formato.startswith('Planilla original') else ['xlsx'], key='import_excel')
    if uploaded and formato.startswith('Planilla original'):
        try:
            raw = uploaded.getvalue()
            if uploaded.name.lower().endswith('.csv'):
                data = {'ventas': sales_file(raw, uploaded.name)}
            else:
                try:
                    data = workbook(raw)
                except ValueError as e:
                    if 'No se encontraron hojas' not in str(e):raise
                    data = {'ventas': sales_file(raw, uploaded.name)}
            for kind, df in data.items():
                st.subheader(f'{kind.capitalize()} ({len(df)} filas)')
                st.dataframe(df.head(10), use_container_width=True)
            st.caption('La importación reemplaza las tablas seleccionadas en esta sesión; no escribe en Supabase ni modifica FUDO. El CSV debe incluir los nombres de columnas del modelo.')
            if st.button('Usar en sesión actual', type='primary', key='import_original'):
                st.session_state.uploaded_data = {**st.session_state.get('uploaded_data', {}), **data}
                st.success('Datos cargados. Selecciona Archivos importados en el menú lateral.')
        except Exception as e:
            st.error(f'Error al procesar el archivo: {e}')
        return

    if uploaded:
        try:
            data = load_excel_by_module(uploaded.getvalue())
            st.success(f'Hojas cargadas: {", ".join(data.keys())}')

            # Mostrar vistas previas
            for kind, df in data.items():
                st.subheader(f'{EXPECTED_SHEETS.get(kind, kind)} ({len(df)} filas)')
                st.dataframe(preview_dataframe(df), use_container_width=True)

            # Botón para guardar en Supabase
            if is_supabase_configured():
                if st.button('Guardar en Supabase', type='primary'):
                    url = st.secrets['supabase']['url']
                    key = st.secrets['supabase']['anon_key']
                    token = get_access_token()
                    summary = save_to_supabase(data, url, key, token)
                    st.session_state.pop('live_data', None)
                    total = sum(summary.values())
                    st.success(f'Guardado en Supabase: {total} registros totales.')
                    for k, v in summary.items():
                        st.write(f'• {k}: {v}')
            else:
                st.info('Modo Demostración: los datos se cargan en la sesión actual, no se guardan en Supabase.')
                if st.button('Usar en sesión actual', type='secondary'):
                    # Convertir la planilla de carga al formato analítico.
                    converted = {}
                    catalog = data.get('ingredientes', st.session_state.get('uploaded_data', {}).get('ingredientes', pd.DataFrame()))
                    for kind, df in data.items():
                        df = df.copy()
                        if kind == 'compras' and 'nombre_ingrediente' not in df and 'cod_ingrediente' in catalog and 'nombre_ingrediente' in catalog:
                            df['nombre_ingrediente'] = df.cod_ingrediente.map(catalog.drop_duplicates('cod_ingrediente').set_index('cod_ingrediente').nombre_ingrediente)
                        converted[kind] = normalize(df, kind)
                    st.session_state.uploaded_data = {**st.session_state.get('uploaded_data', {}), **converted}
                    st.success('Datos cargados en la sesión. Selecciona "Archivos importados" en el menú lateral.')
        except Exception as e:
            st.error(f'Error al procesar el archivo: {e}')
