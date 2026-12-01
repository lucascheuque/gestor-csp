import streamlit as st
from src.auth import is_authenticated, login_user


def render():
    if is_authenticated():
        return
    st.markdown('<div class="csp-auth-heading"><h1>Bienvenido a Gestor CSP</h1><p>Ingresa tus datos para acceder al panel de gestión.</p></div>', unsafe_allow_html=True)
    with st.form('login_form', clear_on_submit=False, border=False):
        rut = st.text_input('RUT', placeholder='12345678-9')
        password = st.text_input('Contraseña', type='password', placeholder='Tu contraseña')
        submit = st.form_submit_button('Iniciar sesión', type='primary', use_container_width=True)
    if submit:
        if not rut.strip() or not password:
            st.error('Completa ambos campos.')
        else:
            login_user(rut.strip(), password)
    st.caption('¿No tienes cuenta? Selecciona Registrarse arriba.')
