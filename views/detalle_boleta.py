import streamlit as st
import pandas as pd
import requests
from src.ui import heading, cards, clp
from src.auth import require_auth, get_access_token, get_current_user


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


def _patch(table, filters, data, key, url, token):
    params = '&'.join([f'{k}=eq.{v}' for k, v in filters.items()])
    try:
        r = requests.patch(
            f'{url.rstrip("/")}/rest/v1/{table}?{params}',
            headers=_supabase_headers(token),
            json=data,
            timeout=20,
        )
        return r.status_code in (200, 204), r.text
    except Exception as e:
        return False, str(e)


def render():
    require_auth()
    heading('Detalle de Boleta', 'Validación de cantidades recibidas vs pedidas por línea.')

    token = get_access_token()
    url, key = _get_cfg()
    supabase_ok = url is not None and key is not None and token is not None

    # Seleccionar boleta
    boletas = _fetch('boletas', 'num_boleta,rut_proveedor,fecha_emision,total,estado_recepcion', order='fecha_emision.desc', key=key, url=url) if supabase_ok else \
        st.session_state.get('boletas_demo', [])

    if not boletas:
        st.info('No hay boletas registradas. Cree una boleta primero en "Compras & Gastos".')
        return

    boleta_opts = {b['num_boleta']: b for b in boletas}
    selected_num = st.selectbox('Seleccionar boleta', list(boleta_opts.keys()), key='det_boleta_num')
    boleta = boleta_opts[selected_num]

    cards([('Proveedor', str(boleta.get('rut_proveedor', '-')), 'RUT del proveedor', '', 'doc'), ('Fecha', str(boleta.get('fecha_emision', '-')), 'Emisión de la boleta', '', 'doc'), ('Monto total', clp(pd.to_numeric(boleta.get('total'), errors='coerce')), 'CLP', '', 'wallet')])

    # Obtener detalles de la boleta
    detalles = _fetch('detalle_boleta', '*', filters={'num_boleta': selected_num}, key=key, url=url) if supabase_ok else \
        [d for d in st.session_state.get('detalle_boleta_demo', []) if d.get('num_boleta') == selected_num]

    if not detalles:
        st.info('Esta boleta no tiene detalles aún. Agregue líneas abajo.')
        detalles = []

    st.subheader('Líneas de la boleta')

    # Editar cada línea
    for i, d in enumerate(detalles):
        with st.container(border=True):
            col1, col2, col3, col4 = st.columns([3, 2, 2, 3])
            with col1:
                st.write(f'**{d.get("cod_ingrediente", "-")}**')
            with col2:
                st.write(f'Pedido: {d.get("cantidad_pedida", 0)}')
            with col3:
                recibido = st.number_input(
                    'Recibido',
                    min_value=0,
                    value=float(d.get('cantidad_recibida', 0)),
                    key=f'det_recibido_{i}',
                )
            with col4:
                obs = st.text_input(
                    'Observación',
                    value=d.get('observacion_detalle', '') or '',
                    key=f'det_obs_{i}',
                )

            if st.button('Guardar línea', key=f'det_save_{i}'):
                if supabase_ok:
                    ok, err = _patch('detalle_boleta', {'id_detalle': d['id_detalle']}, {
                        'cantidad_recibida': recibido,
                        'observacion_detalle': obs,
                    }, key, url, token)
                    if ok:
                        st.success('Línea actualizada.')
                    else:
                        st.error(f'Error: {err}')
                else:
                    st.session_state.detalle_boleta_demo[i]['cantidad_recibida'] = recibido
                    st.session_state.detalle_boleta_demo[i]['observacion_detalle'] = obs
                    st.success('Línea actualizada (modo demo).')

    # Agregar nueva línea
    st.divider()
    st.subheader('Agregar línea a la boleta')

    ingredientes = _fetch('ingredientes', 'cod_ingrediente,nombre_ingrediente', key=key, url=url) if supabase_ok else \
        st.session_state.get('uploaded_data', {}).get('ingredientes', pd.DataFrame()).to_dict('records')

    if ingredientes:
        ing_opts = {i['cod_ingrediente']: i['nombre_ingrediente'] for i in ingredientes}
        col1, col2, col3, col4 = st.columns([3, 2, 2, 3])
        with col1:
            ing_cod = st.selectbox('Ingrediente', list(ing_opts.keys()), format_func=lambda x: f'{x} - {ing_opts[x]}', key='det_ing_cod')
        with col2:
            pedida = st.number_input('Cantidad pedida', min_value=0.0, value=0.0, step=0.1, key='det_ing_pedida')
        with col3:
            recibida = st.number_input('Cantidad recibida', min_value=0.0, value=0.0, step=0.1, key='det_ing_recibida')
        with col4:
            precio = st.number_input('Precio unitario (CLP)', min_value=0.0, value=0.0, step=100.0, key='det_ing_precio')
        obs_nueva = st.text_input('Observación', key='det_ing_obs')

        if st.button('Agregar línea', type='primary', key='det_ing_add'):
            subtotal = pedida * precio
            nuevo_det = {
                'num_boleta': selected_num,
                'cod_ingrediente': ing_cod,
                'cantidad_pedida': pedida,
                'cantidad_recibida': recibida,
                'precio_unitario': precio,
                'subtotal': subtotal,
                'observacion_detalle': obs_nueva,
            }
            if supabase_ok:
                ok, err = _post('detalle_boleta', nuevo_det, key, url, token)
                if ok:
                    st.success('Línea agregada.')
                    st.rerun()
                else:
                    st.error(f'Error: {err}')
            else:
                st.session_state.setdefault('detalle_boleta_demo', []).append({**nuevo_det, 'id_detalle': len(st.session_state.get('detalle_boleta_demo', [])) + 1})
                st.success('Línea agregada (modo demo).')
                st.rerun()
    else:
        st.info('No hay ingredientes registrados.')

    # Actualizar estado de recepción de la boleta
    st.divider()
    st.subheader('Estado de recepción de la boleta')
    estado_actual = boleta.get('estado_recepcion', 'NO_RECIBIDO')
    nuevo_estado = st.selectbox(
        'Estado general de recepción',
        ['NO_RECIBIDO', 'PARCIALMENTE_RECIBIDO', 'RECIBIDO'],
        index=['NO_RECIBIDO', 'PARCIALMENTE_RECIBIDO', 'RECIBIDO'].index(estado_actual) if estado_actual in ['NO_RECIBIDO', 'PARCIALMENTE_RECIBIDO', 'RECIBIDO'] else 0,
        key='det_estado_boleta',
    )
    if st.button('Actualizar estado boleta', key='det_estado_btn'):
        if supabase_ok:
            ok, err = _patch('boletas', {'num_boleta': selected_num}, {'estado_recepcion': nuevo_estado}, key, url, token)
            if ok:
                st.success('Estado de boleta actualizado.')
            else:
                st.error(f'Error: {err}')
        else:
            st.session_state.boletas_demo = [
                {**b, 'estado_recepcion': nuevo_estado} if b['num_boleta'] == selected_num else b
                for b in st.session_state.boletas_demo
            ]
            st.success('Estado actualizado (modo demo).')
