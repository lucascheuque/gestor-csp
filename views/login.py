import streamlit as st
from src.auth import is_authenticated, login_user

def render():
    if is_authenticated():
        st.info('Ya tienes una sesión activa.')
        return

    st.title('Iniciar sesión')
    st.caption('Ingresa tu RUT y contraseña para acceder al sistema.')

    with st.form('login_form', clear_on_submit=False):
        rut = st.text_input('RUT', placeholder='Ej: 12345678-9')
        password = st.text_input('Contraseña', type='password')
        submit = st.form_submit_button('Ingresar', type='primary', use_container_width=True)

    if submit:
        if not rut or not password:
            st.error('Completa ambos campos.')
        else:
            login_user(rut.strip(), password)

    st.divider()
    st.caption('¿No tienes cuenta? Regístrate desde la opción "Registrarse" en el menú.')
