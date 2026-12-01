import streamlit as st
from src.auth import register_user, is_authenticated, is_supabase_configured


def render():
    if is_authenticated():
        return
    st.markdown('<div class="csp-auth-heading"><h1>Crea tu cuenta</h1><p>Comienza a utilizar Gestor CSP.</p></div>', unsafe_allow_html=True)
    if is_supabase_configured():
        st.info('Contacta al administrador para solicitar una cuenta real. El registro público está deshabilitado.')
        return
    with st.form('registro_form', clear_on_submit=False, border=False):
        nombre = st.text_input('Nombre completo', placeholder='Nombre de demostración')
        rut = st.text_input('RUT', placeholder='12345678-9')
        correo = st.text_input('Correo electrónico', placeholder='demo@ejemplo.cl')
        password = st.text_input('Contraseña', type='password')
        confirmar = st.text_input('Confirmar contraseña', type='password')
        rol = st.selectbox('Rol de demostración', ['Funcionario', 'Administrador', 'Gerente'])
        submit = st.form_submit_button('Registrarme', type='primary', use_container_width=True)
    if submit:
        if not all([rut.strip(), nombre.strip(), correo.strip(), password]):
            st.error('Todos los campos son obligatorios.')
        elif '@' not in correo:
            st.error('Ingresa un correo electrónico válido.')
        elif password != confirmar:
            st.error('Las contraseñas no coinciden.')
        elif register_user(rut.strip(), nombre.strip(), correo.strip(), password, rol):
            st.rerun()
    st.caption('¿Ya tienes cuenta? Selecciona Iniciar sesión arriba.')
