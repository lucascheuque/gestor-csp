import streamlit as st
from src.auth import register_user, is_authenticated

def render():
    if is_authenticated():
        st.info('Ya tienes una sesión activa.')
        return

    st.title('Registrarse')
    st.caption('Crea tu cuenta de usuario en el sistema.')

    with st.form('registro_form', clear_on_submit=False):
        rut = st.text_input('RUT', placeholder='Ej: 12345678-9')
        nombre = st.text_input('Nombre completo')
        correo = st.text_input('Correo electrónico')
        password = st.text_input('Contraseña', type='password')
        rol = st.selectbox('Rol', ['Gerente', 'Administrador', 'Funcionario'])
        submit = st.form_submit_button('Registrar', type='primary', use_container_width=True)

    if submit:
        if not rut or not nombre or not correo or not password:
            st.error('Todos los campos son obligatorios.')
        elif '@' not in correo:
            st.error('Ingresa un correo electrónico válido.')
        else:
            register_user(rut.strip(), nombre.strip(), correo.strip(), password, rol)

    st.divider()
    st.caption('¿Ya tienes cuenta? Inicia sesión desde la opción "Iniciar sesión" en el menú.')
