import streamlit as st
import pandas as pd
from src.importer import load_excel_by_module, save_to_supabase, preview_dataframe, EXPECTED_SHEETS
from src.auth import require_auth, is_supabase_configured, get_access_token

def render():
    require_auth()
    st.title('Importación de datos')
    st.caption('Sube un archivo Excel con una hoja por módulo: Ventas, Compras, Ingredientes, Proveedores, Recetas.')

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

    uploaded = st.file_uploader('Seleccionar archivo Excel (.xlsx)', type=['xlsx'], key='import_excel')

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
                    total = sum(summary.values())
                    st.success(f'Guardado en Supabase: {total} registros totales.')
                    for k, v in summary.items():
                        st.write(f'• {k}: {v}')
            else:
                st.info('Modo Demostración: los datos se cargan en la sesión actual, no se guardan en Supabase.')
                if st.button('Usar en sesión actual', type='secondary'):
                    st.session_state.uploaded_data = data
                    st.success('Datos cargados en la sesión. Selecciona "Archivos importados" en el menú lateral.')
        except Exception as e:
            st.error(f'Error al procesar el archivo: {e}')
