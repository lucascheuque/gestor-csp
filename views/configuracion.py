import streamlit as st
from src.ui import heading, section
from src.auth import require_auth, get_current_user


def render():
    require_auth()
    
    heading('Configuración', 'Preferencias del usuario y del sistema.')
    
    user = get_current_user()
    usuario_actual = st.session_state.get('auth_user', {})
    
    section('Preferencias visuales', 'Personaliza la apariencia de tu espacio de trabajo.')
    
    tema_actual = usuario_actual.get('tema', 'claro')
    tema_nuevo = st.radio(
        'Tema de la interfaz',
        ['claro', 'oscuro'],
        index=0 if tema_actual == 'claro' else 1,
        horizontal=True,
        label_visibility='collapsed'
    )
    
    if st.button('Cambiar tema', type='primary'):
        st.session_state.auth_user['tema'] = tema_nuevo
        if tema_nuevo == 'oscuro':
            st.markdown(
                '''
                <style>
                [data-testid="stApp"] {background: #121212; color: #EAEAEA;}
                [data-testid="stSidebar"] {background: #1E1E1E; color: #EAEAEA;}
                .stMarkdown, .stText, .stLabel {color: #EAEAEA;}
                </style>
                ''',
                unsafe_allow_html=True
            )
        st.session_state.tema_guardado = tema_nuevo
        st.success(f'Tema cambiado a: **{tema_nuevo}**')
        st.rerun()
    
    st.divider()
    
    section('Navegación personalizada', 'Organiza tus accesos más utilizados.')
    
    orden_actual = usuario_actual.get('orden_paginas')
    orden_base = ['Dashboard', 'Ventas', 'Compras & Gastos', 'Detalle de Boleta', 'Recetas', 'Inventario', 'Proveedores', 'Reportes', 'Importación de datos', 'Usuarios', 'Configuración']
    if user.get('rol') != 'Gerente':
        orden_base.remove('Usuarios')
    
    st.caption('Selecciona las páginas en el orden deseado. Las demás aparecerán al final.')
    
    if 'orden_personalizado' not in st.session_state:
        st.session_state.orden_personalizado = list(orden_actual) if orden_actual else orden_base
    
    nuevo_orden = st.multiselect(
        'Selecciona el orden de las páginas:',
        options=orden_base,
        default=[x for x in st.session_state.orden_personalizado if x in orden_base],
        key='seleccion_orden'
    )
    
    col1, col2 = st.columns([3, 1])
    with col1:
        if st.button('Actualizar orden', key='actualizar_orden'):
            st.session_state.auth_user['orden_paginas'] = nuevo_orden
            st.session_state.orden_personalizado = nuevo_orden
            st.success('Orden de páginas actualizado.')
            st.rerun()
    with col2:
        if st.button('Restaurar orden por defecto', key='restaurar_orden'):
            st.session_state.auth_user['orden_paginas'] = None
            st.session_state.orden_personalizado = orden_base
            st.success('Orden restaurado a valores por defecto.')
            st.rerun()
    
    st.divider()
    
    section('Estado de la cuenta', 'Datos de la sesión actual.')
    
    col1, col2 = st.columns(2)
    with col1:
        st.info(f'**RUT:** {user.get("rut", "-")}')
        st.info(f'**Nombre:** {user.get("nombre", "-")}')
    with col2:
        st.info(f'**Correo:** {user.get("correo", "-")}')
        st.info(f'**Rol:** {user.get("rol", "-")}')
    
    st.caption('Nota: Los cambios se aplican inmediatamente. En modo demo, los cambios no se guardan en Supabase.')


def aplicar_tema():
    """Aplica el tema del usuario a la interfaz."""
    user = get_current_user()
    tema = user.get('tema', 'claro')
    
    if tema == 'oscuro':
        st.markdown(
            '''
            <style>
            [data-testid="stApp"] {background: #121212; color: #EAEAEA;}
            [data-testid="stSidebar"] {background: #1E1E1E; color: #EAEAEA;}
            .stMarkdown, .stText, .stLabel, .stTextInput, .stSelectbox, .stTextArea {color: #EAEAEA; background-color: #2D2D2D;}
            </style>
            ''',
            unsafe_allow_html=True
        )
    return tema