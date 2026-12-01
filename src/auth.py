import streamlit as st
import hashlib
import requests
from src.data import login as supabase_login_raw

SUPABASE_URL = None
SUPABASE_KEY = None


def _get_supabase_cfg():
    """Lee configuración de Supabase desde st.secrets."""
    try:
        cfg = st.secrets['supabase']
        return cfg['url'], cfg['anon_key']
    except Exception:
        return None, None


def is_supabase_configured() -> bool:
    url, key = _get_supabase_cfg()
    return url is not None and key is not None


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode('utf-8')).hexdigest()


def is_authenticated() -> bool:
    return st.session_state.get('auth_user') is not None


def get_current_user():
    """Obtiene el usuario actual con valores por defecto para tema y orden de páginas."""
    user = st.session_state.get('auth_user', {})
    defaults = {
        'rut': '-', 'nombre': 'Usuario', 'correo': '-', 
        'rol': 'Funcionario', 'tema': 'claro', 'orden_paginas': None
    }
    defaults.update(user)
    return defaults


def get_access_token():
    return st.session_state.get('access_token')


def login_user(rut: str, password: str):
    """Autentica un usuario por RUT + contraseña.
    
    Si Supabase no está configurado (modo Demostración), permite login local
    con cualquier RUT/contraseña y asigna rol Funcionario por defecto.
    Si Supabase está configurado, usa el flujo real de Supabase Auth.
    """
    global SUPABASE_URL, SUPABASE_KEY
    if SUPABASE_URL is None or SUPABASE_KEY is None:
        SUPABASE_URL, SUPABASE_KEY = _get_supabase_cfg()

    # --- MODO DEMO (sin Supabase) ---
    if not SUPABASE_URL or not SUPABASE_KEY:
        st.session_state.auth_user = {
            'rut': rut.strip(),
            'nombre': 'Usuario Demo',
            'correo': 'demo@gestorcsp.cl',
            'rol': 'Funcionario',
            'tema': 'claro',
            'orden_paginas': None,
        }
        st.session_state.access_token = None
        st.session_state.auth_provider = 'demo'
        st.success(f'Inicio de sesión en modo Demostración como {rut.strip()}.')
        st.rerun()
        return True

    # --- MODO SUPABASE ---
    # 1. Buscar email por RUT en la tabla usuarios
    try:
        r = requests.get(
            f'{SUPABASE_URL.rstrip("/")}/rest/v1/usuarios',
            headers={
                'apikey': SUPABASE_KEY,
                'Authorization': f'Bearer {SUPABASE_KEY}',
            },
            params={'select': 'rut,nombre,correo,rol,activo,tema,orden_paginas', 'rut': f'eq.{rut}'},
            timeout=20,
        )
        if not r.ok:
            st.error('Error consultando usuarios. Verifica conexión a Supabase.')
            return False
        rows = r.json()
        if not rows:
            st.error('RUT no registrado.')
            return False
        user_row = rows[0]
        if not user_row.get('activo'):
            st.error('Usuario desactivado. Contacta al Gerente.')
            return False
        email = user_row['correo']
        nombre = user_row['nombre']
        rol = user_row['rol']
        tema = user_row.get('tema', 'claro')
        orden_paginas = user_row.get('orden_paginas')
    except Exception as e:
        st.error(f'Error buscando usuario: {e}')
        return False

    # 2. Autenticar con Supabase Auth (email + password)
    try:
        session = supabase_login_raw(SUPABASE_URL, SUPABASE_KEY, email, password)
    except Exception as e:
        st.error('Contraseña incorrecta o error de autenticación.')
        return False

    # 3. Guardar sesión
    st.session_state.auth_user = {
        'rut': rut,
        'nombre': nombre,
        'correo': email,
        'rol': rol,
        'tema': tema,
        'orden_paginas': orden_paginas,
    }
    st.session_state.access_token = session
    st.session_state.auth_provider = 'supabase'
    st.rerun()
    return True


def register_user(rut: str, nombre: str, correo: str, password: str, rol: str):
    """Registra un nuevo usuario.
    
    Si Supabase no está configurado (modo Demostración), guarda solo en sesión.
    Si Supabase está configurado, crea en Supabase Auth e inserta en tabla usuarios.
    """
    global SUPABASE_URL, SUPABASE_KEY
    if SUPABASE_URL is None or SUPABASE_KEY is None:
        SUPABASE_URL, SUPABASE_KEY = _get_supabase_cfg()

    # --- MODO DEMO (sin Supabase) ---
    if not SUPABASE_URL or not SUPABASE_KEY:
        st.session_state.auth_user = {
            'rut': rut.strip(),
            'nombre': nombre.strip(),
            'correo': correo.strip(),
            'rol': rol,
            'tema': 'claro',
            'orden_paginas': None,
        }
        st.session_state.access_token = None
        st.session_state.auth_provider = 'demo'
        st.success(f'Usuario {rut.strip()} registrado en modo Demostración. Ya puedes iniciar sesión.')
        return True

    # --- MODO SUPABASE ---
    # 1. Crear en Supabase Auth
    try:
        r = requests.post(
            f'{SUPABASE_URL.rstrip("/")}/auth/v1/signup',
            headers={
                'apikey': SUPABASE_KEY,
                'Content-Type': 'application/json',
            },
            json={'email': correo, 'password': password},
            timeout=20,
        )
        if not r.ok:
            error_msg = r.json().get('msg', 'Error al registrar en Supabase Auth')
            st.error(error_msg)
            return False
    except Exception as e:
        st.error(f'Error creando cuenta de autenticación: {e}')
        return False

    # 2. Insertar en tabla usuarios (público)
    try:
        r2 = requests.post(
            f'{SUPABASE_URL.rstrip("/")}/rest/v1/usuarios',
            headers={
                'apikey': SUPABASE_KEY,
                'Authorization': f'Bearer {SUPABASE_KEY}',
                'Content-Type': 'application/json',
            },
            json={
                'rut': rut,
                'nombre': nombre,
                'correo': correo,
                'password_hash': hash_password(password),
                'rol': rol,
                'activo': True,
                'tema': 'claro',
            },
            timeout=20,
        )
        if not r2.ok:
            st.error('Error guardando datos del usuario en la base de datos.')
            return False
    except Exception as e:
        st.error(f'Error guardando usuario: {e}')
        return False

    st.success('Usuario registrado correctamente. Ya puedes iniciar sesión.')
    return True


def logout_user():
    """Cierra sesión y limpia el estado."""
    token = get_access_token()
    provider = st.session_state.get('auth_provider', 'demo')

    if provider == 'supabase' and token and SUPABASE_URL:
        try:
            requests.post(
                f'{SUPABASE_URL.rstrip("/")}/auth/v1/logout',
                headers={
                    'apikey': SUPABASE_KEY or '',
                    'Authorization': f'Bearer {token}',
                },
                timeout=10,
            )
        except Exception:
            pass

    st.session_state.pop('auth_user', None)
    st.session_state.pop('access_token', None)
    st.session_state.pop('auth_provider', None)
    st.rerun()


def require_auth():
    if not is_authenticated():
        st.warning('Debes iniciar sesión para acceder a este módulo.')
        st.stop()


def require_role(allowed_roles: list):
    require_auth()
    user = get_current_user()
    if user.get('rol') not in allowed_roles:
        st.error('No tienes permisos para acceder a este módulo.')
        st.stop()
