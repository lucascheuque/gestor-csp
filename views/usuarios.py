import streamlit as st
import pandas as pd
from src.ui import heading, cards, section
from src.auth import require_role, is_authenticated
from src.data import COLS
import requests


def _get_cfg():
    try:
        return st.secrets['supabase']['url'], st.secrets['supabase']['anon_key']
    except Exception:
        return None, None


def _fetch_users(url, key, token):
    try:
        r = requests.get(
            f'{url.rstrip("/")}/rest/v1/usuarios',
            headers={'apikey': key, 'Authorization': f'Bearer {token}'},
            params={'select': 'rut,nombre,correo,rol,activo,tema,orden_paginas'},
            timeout=20,
        )
        return r.json() if r.ok else []
    except Exception:
        return []


def _update_user(url, key, token, rut, data):
    try:
        r = requests.patch(
            f'{url.rstrip("/")}/rest/v1/usuarios',
            headers={'apikey': key, 'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
            params={'rut': f'eq.{rut}'},
            json=data,
            timeout=20,
        )
        return r.ok
    except Exception:
        return False


def render():
    if not is_authenticated():
        st.warning('Debes iniciar sesión.')
        st.stop()
    
    require_role(['Gerente'])
    
    heading('Usuarios', 'Gestión de usuarios, roles y permisos. Solo accesible para Gerentes.')
    
    url, key = _get_cfg()
    supabase_ok = url is not None and key is not None
    
    if supabase_ok and 'access_token' in st.session_state:
        token = st.session_state.access_token
        users = _fetch_users(url, key, token)
    else:
        users = st.session_state.get('usuarios_demo', [])
    
    if not users:
        st.success('No hay usuarios registrados aún.')
        return
    
    df = pd.DataFrame(users)
    
    cards([('Usuarios', len(df), 'Cuentas disponibles', '', 'doc'), ('Gerentes', int(df.rol.eq('Gerente').sum()), 'Gestión autorizada', '', 'target'), ('Administradores', int(df.rol.eq('Administrador').sum()), 'Cuentas de administración', '', 'stock')])
    section('Lista de usuarios', 'Filtra las cuentas por rol y administra sus permisos.')
    
    col1, col2 = st.columns([3, 1])
    with col1:
        filtro_rol = st.multiselect('Filtrar por rol', ['Gerente', 'Administrador', 'Funcionario'], default=['Gerente', 'Administrador', 'Funcionario'])
    with col2:
        st.markdown('<!-- spacer -->')
    
    df_filtrado = df[df['rol'].isin(filtro_rol)] if filtro_rol else df
    
    for i, row in df_filtrado.iterrows():
        rut = row['rut']
        estado = '✅ Activo' if row.get('activo', True) else '❌ Inactivo'
        
        with st.container(border=True):
            col1, col2, col3, col4, col5 = st.columns([3, 2, 2, 2, 3])
            with col1:
                st.write(f'**{row.get("nombre", rut)}**')
                st.caption(f'RUT: {rut}')
            with col2:
                st.write(f'Rol: {row.get("rol", "-")}')
            with col3:
                st.write(f'Tema: {row.get("tema", "claro")}')
            with col4:
                st.write(estado)
            with col5:
                if st.button('Editar', key=f'edit_{rut}'):
                    st.session_state.edit_user_rut = rut
    
    if 'edit_user_rut' in st.session_state:
        rut_a_editar = st.session_state.edit_user_rut
        st.session_state.edit_mode = True
        st.session_state.edit_user_data = df[df['rut'] == rut_a_editar].iloc[0].to_dict() if not df[df['rut'] == rut_a_editar].empty else {}
    
    if st.session_state.get('edit_mode', False):
        st.divider()
        st.subheader('Editar usuario')
        
        data = st.session_state.get('edit_user_data', {})
        
        col1, col2 = st.columns(2)
        with col1:
            nombre = st.text_input('Nombre', value=data.get('nombre', ''), key='edit_nombre')
            correo = st.text_input('Correo', value=data.get('correo', ''), key='edit_correo')
        with col2:
            rol = st.selectbox('Rol', ['Gerente', 'Administrador', 'Funcionario'], index=['Gerente', 'Administrador', 'Funcionario'].index(data.get('rol', 'Funcionario')), key='edit_rol')
            tema = st.selectbox('Tema', ['claro', 'oscuro'], index=0 if data.get('tema', 'claro') == 'claro' else 1, key='edit_tema')
        
        st.markdown('<!-- spacer -->')
        
        if st.button('Guardar cambios', key='save_user'):
            update_data = {
                'nombre': nombre,
                'correo': correo,
                'rol': rol,
                'tema': tema,
            }
            
            if supabase_ok and 'access_token' in st.session_state:
                if _update_user(url, key, token, rut_a_editar, update_data):
                    st.success('Usuario actualizado.')
                else:
                    st.error('Error al actualizar usuario.')
            else:
                st.session_state.usuarios_demo = [
                    {**u, **update_data, 'rut': rut_a_editar} if u.get('rut') == rut_a_editar else u
                    for u in st.session_state.get('usuarios_demo', [])
                ]
                st.success('Usuario actualizado (modo demo).')
            
            st.session_state.edit_mode = False
            st.session_state.pop('edit_user_rut', None)
            st.rerun()
        
        if st.button('Cancelar', key='cancel_edit'):
            st.session_state.edit_mode = False
            st.session_state.pop('edit_user_rut', None)
            st.rerun()
    
    st.divider()
    st.subheader('¿Quieres agregar un nuevo usuario?')
    st.markdown('Un administrador debe crear usuarios desde el formulario de Registro.')