import streamlit as st
import pandas as pd
import requests
<<<<<<< Updated upstream
from src.ui import heading, section
from src.auth import require_auth, get_access_token, get_current_user
=======
from src.ui import heading
from src.auth import require_auth, get_access_token
>>>>>>> Stashed changes


def _supabase_headers(token):
    return {
        'apikey': st.secrets['supabase']['anon_key'],
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
    }


def _get_cfg():
    try:
        return st.secrets['supabase']['url'], st.secrets['supabase']['anon_key']
    except Exception:
        return None, None


def _fetch(table, fields, filters=None, order=None, limit=None, key=None, url=None):
    params = {'select': fields}
    if filters:
        for k, v in filters.items():
            params[k] = f'eq.{v}'
    if order:
        params['order'] = order
    if limit:
        params['limit'] = str(limit)
    try:
        r = requests.get(
            f'{url.rstrip("/")}/rest/v1/{table}',
            headers={'apikey': key, 'Authorization': f'Bearer {key}'},
            params=params,
            timeout=20,
        )
        return r.json() if r.ok else []
    except Exception:
        return []


def _post(table, data, key, url, token):
    try:
        r = requests.post(
            f'{url.rstrip("/")}/rest/v1/{table}',
            headers=_supabase_headers(token),
            json=data,
            timeout=20,
        )
        return r.status_code in (200, 201), r.text
    except Exception as e:
        return False, str(e)


def _uploaded_df(key_name):
    data = st.session_state.get('uploaded_data', {})
    if isinstance(data, dict):
        df = data.get(key_name)
        if isinstance(df, pd.DataFrame) and not df.empty:
            return df.copy()
    return pd.DataFrame()


def render():
    require_auth()
    heading('Compras & Gastos', 'Registro de boletas de compra a proveedores.')

    token = get_access_token()
    url, key = _get_cfg()
    supabase_ok = url is not None and key is not None and token is not None

    tab1, tab2 = st.tabs(['Nueva boleta', 'Histórico de boletas'])

    with tab1:
        section('Registro de boleta de compra', 'Utiliza esta función solo cuando el dato no se encuentre disponible en FUDO.')

        prov_uploaded = _uploaded_df('proveedores')
        proveedores = (
            _fetch('proveedores', 'rut_proveedor,nombre', key=key, url=url)
            if supabase_ok
            else prov_uploaded.to_dict('records')
        )

        if not proveedores:
            st.info('No hay proveedores registrados. Importe datos primero.')
            return

        prov_opts = {p['nombre']: p['rut_proveedor'] for p in proveedores if p.get('nombre') and p.get('rut_proveedor')}
        if not prov_opts:
            st.info('No hay proveedores válidos disponibles.')
            return

        col1, col2 = st.columns(2)
        with col1:
            prov_nombre = st.selectbox('Proveedor', list(prov_opts.keys()), key='compra_prov')
            rut_prov = prov_opts[prov_nombre]
            num_boleta = st.text_input('Número de boleta', key='compra_num')
            fecha = st.date_input('Fecha de emisión', key='compra_fecha')
        with col2:
            total = st.number_input('Monto total (CLP)', min_value=0, value=0, step=1000, key='compra_total')
            medio_pago = st.selectbox('Medio de pago', ['Efectivo', 'Transferencia', 'Cheque', 'Crédito'], key='compra_medio')
            estado_pago = st.selectbox('Estado de pago', ['PAGADO', 'NO_PAGADO', 'PENDIENTE'], key='compra_estado_pago')
            estado_recepcion = st.selectbox('Estado de recepción', ['NO_RECIBIDO', 'PARCIALMENTE_RECIBIDO', 'RECIBIDO'], key='compra_estado_rec')
        observacion = st.text_area('Observación general', key='compra_obs')

        if st.button('Registrar boleta', type='primary', key='btn_compra'):
            if not num_boleta:
                st.error('El número de boleta es obligatorio.')
                return

            boleta = {
                'num_boleta': num_boleta,
                'rut_proveedor': rut_prov,
                'fecha_emision': str(fecha),
                'total': total,
                'medio_pago': medio_pago,
                'estado_pago': estado_pago,
                'estado_recepcion': estado_recepcion,
                'observacion_general': observacion,
            }

            if supabase_ok:
                ok, err = _post('boletas', boleta, key, url, token)
                if ok:
                    st.success(f'Boleta {num_boleta} registrada.')
                    st.info('Ahora vaya a "Detalle de Boleta" para registrar los artículos recibidos.')
                else:
                    st.error(f'Error guardando boleta: {err}')
            else:
                st.session_state.setdefault('boletas_demo', []).append(boleta)
                st.success(f'Boleta {num_boleta} registrada (modo sesión/demo).')

    with tab2:
        section('Histórico de boletas', 'Registros de gestión operativa.')
        if supabase_ok:
            boletas = _fetch('boletas', '*', order='fecha_emision.desc', limit='50', key=key, url=url)
            if boletas:
                st.dataframe(pd.DataFrame(boletas), use_container_width=True, hide_index=True)
            else:
                st.info('Sin boletas registradas.')
        else:
            uploaded_compras = _uploaded_df('compras')
            boletas_demo = st.session_state.get('boletas_demo', [])

            frames = []
            if not uploaded_compras.empty:
                frames.append(uploaded_compras)
            if boletas_demo:
                frames.append(pd.DataFrame(boletas_demo))

            if frames:
                df_hist = pd.concat(frames, ignore_index=True)
                st.dataframe(df_hist, use_container_width=True, hide_index=True)
            else:
                st.info('Sin boletas en sesión ni en modo demo.')