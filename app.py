import streamlit as st
st.set_page_config(page_title='Gestor CSP',page_icon='🍽️',layout='wide',initial_sidebar_state='auto')
import pandas as pd
from src.data import ROOT,COLS,demo,empty,workbook,sales_file,login,supabase_data
from src.kpis import period,bills,cost_analysis
from src.ui import heading, source_banner
from views import reports
st.markdown('<style>'+ (ROOT/'assets/style.css').read_text()+'</style>',unsafe_allow_html=True)
with st.sidebar:
    st.image(str(ROOT/'assets/logo.png'),width=185)
    st.markdown('<div class="csp-brand">GESTOR CSP · GRUPO 12</div><div class="csp-nav-label">Menú principal</div>',unsafe_allow_html=True)
    page=st.radio('Navegación',['Reportes','Ventas','Compras & Gastos','Recetas','Ingredientes','Proveedores','Importación de datos'],label_visibility='collapsed')
    st.divider()
    with st.expander('Configuración y fuente de datos',expanded=False):
        source=st.selectbox('Fuente de información',['Demostración','Archivos importados','Supabase'],key='source')
        target=st.number_input('Meta Food Cost (%)',min_value=1,max_value=100,value=35)
        confirmed=st.checkbox('Confirmo unidades de compra y recetas por porción',help='Si no hay columna unidad_compra, se supone compra en kg, L o unidades según el catálogo. Confirma también que las recetas representan una porción completa y que los montos usan la misma base tributaria.')
    st.caption('Consulta y análisis · No modifica FUDO.')
if source=='Demostración':
    data=demo();source_banner('DEMOSTRACIÓN','Datos académicos del grupo 12 · No son datos reales en vivo')
elif source=='Archivos importados':
    data=st.session_state.get('uploaded_data',{k:empty(k) for k in COLS});source_banner('ARCHIVOS IMPORTADOS','Datos de esta sesión · No guardados en Supabase')
else:
    try:cfg=st.secrets['supabase'];url=cfg['url'];key=cfg['anon_key']
    except Exception:
        st.error('Configura [supabase] en los Secrets de Streamlit. Consulta el README.');st.stop()
    if 'access_token' not in st.session_state:
        heading('Bienvenido a Gestor CSP','Acceso de usuarios autorizados por Supabase Auth.')
        with st.form('login'):
            email=st.text_input('Correo electrónico');password=st.text_input('Contraseña',type='password');submit=st.form_submit_button('Iniciar sesión',type='primary')
        if submit:
            try:st.session_state.access_token=login(url,key,email,password);st.rerun()
            except Exception:st.error('No fue posible iniciar sesión. Verifica la configuración y las credenciales.')
        st.stop()
    if st.sidebar.button('Cerrar sesión'):
        st.session_state.pop('access_token',None);st.session_state.pop('live_data',None);st.rerun()
    if 'live_data' not in st.session_state or st.sidebar.button('Actualizar desde Supabase'):
        try:
            with st.spinner('Consultando Supabase…'):st.session_state.live_data=supabase_data(url,key,st.session_state.access_token)
        except Exception as e:st.error(str(e));st.stop()
    data=st.session_state.live_data;source_banner('SUPABASE','Consulta de solo lectura')
if page=='Importación de datos':
    heading('Importación de datos','Usa los registros existentes. No vuelvas a escribir las ventas del restaurante.')
    st.info('Carga la planilla normalizada del grupo 12 o un archivo de ventas exportado y adaptado a sus seis columnas. La integración directa con FUDO todavía requiere su archivo real o acceso API.')
    with st.expander('Columnas requeridas de ventas'):st.code(', '.join(COLS['ventas']),language='text')
    f=st.file_uploader('Planilla de entrada del grupo 12 (.xlsx)',type=['xlsx'],key='all')
    if f and st.button('Validar y cargar planilla',type='primary'):
        try:
            parsed=workbook(f.getvalue());previous=st.session_state.get('uploaded_data',{k:empty(k) for k in COLS});st.session_state.uploaded_data={**previous,**parsed};st.success('Hojas cargadas: '+', '.join(parsed)+'. Selecciona Archivos importados en el menú lateral.')
        except Exception as e:st.error(str(e))
    f=st.file_uploader('Solo ventas normalizadas (.csv o .xlsx)',type=['csv','xlsx'],key='sales')
    if f and st.button('Validar y reemplazar ventas'):
        try:
            v=sales_file(f.getvalue(),f.name);previous=st.session_state.get('uploaded_data',{k:empty(k) for k in COLS});st.session_state.uploaded_data={**previous,'ventas':v};st.success(f'{len(v)} filas cargadas. Selecciona Archivos importados en el menú lateral.')
        except Exception as e:st.error(str(e))
    with st.expander('Adaptar una exportación de FUDO sin editar el archivo original'):
        st.caption('Selecciona las columnas equivalentes. Usa un reporte detallado por producto, con ventas válidas y montos totales de línea.')
        raw=st.file_uploader('Exportación original (.csv o .xlsx)',type=['csv','xlsx'],key='raw_fudo')
        if raw:
            try:
                from io import BytesIO
                row=st.number_input('Fila de encabezados',min_value=1,max_value=30,value=1,key='fudo_header')
                if raw.name.lower().endswith('.csv'):
                    try: original=pd.read_csv(BytesIO(raw.getvalue()),sep=None,engine='python',header=int(row)-1,dtype=str)
                    except UnicodeDecodeError: original=pd.read_csv(BytesIO(raw.getvalue()),sep=None,engine='python',header=int(row)-1,dtype=str,encoding='latin1')
                else:
                    book=pd.ExcelFile(BytesIO(raw.getvalue()));sheet=st.selectbox('Hoja',book.sheet_names,key='fudo_sheet');original=pd.read_excel(book,sheet_name=sheet,header=int(row)-1,dtype=str)
                fields=list(original.columns.astype(str));original.columns=fields;mapping={}
                for field in COLS['ventas']:
                    mapping[field]=st.selectbox(field,['Seleccionar…']+fields,index=fields.index(field)+1 if field in fields else 0,key='fudo_map_'+field)
                st.dataframe(original.head(5),hide_index=True,use_container_width=True)
                if st.button('Importar datos mapeados'):
                    if 'Seleccionar…' in mapping.values() or len(set(mapping.values()))!=len(mapping):raise ValueError('Selecciona seis columnas diferentes.')
                    from src.data import normalize
                    v=normalize(original[list(mapping.values())].rename(columns={v:k for k,v in mapping.items()}),'ventas')
                    previous=st.session_state.get('uploaded_data',{k:empty(k) for k in COLS});st.session_state.uploaded_data={**previous,'ventas':v};st.success(f'{len(v)} filas importadas. Selecciona Archivos importados.')
            except Exception as e:st.error(str(e))
    st.warning('Las cargas reemplazan la categoría correspondiente en esta sesión, no acumulan filas ni escriben en FUDO o Supabase. No se deduplican ventas individuales sin un ID de origen.')
    st.stop()
v,c,ing,rec,prov=[data[k] for k in ['ventas','compras','ingredientes','recetas','proveedores']]
all_dates=pd.concat([v.fecha,c.fecha_emision]).dropna();today=pd.Timestamp.today().normalize();lo=all_dates.min() if len(all_dates) else today;hi=all_dates.max() if len(all_dates) else today
with st.sidebar:
    st.markdown('<div class="csp-nav-label">Período de análisis</div>',unsafe_allow_html=True)
    dates=st.date_input('Período de análisis',value=(lo.date(),hi.date()),min_value=min(lo,today).date(),max_value=max(hi,today).date(),key='period_'+source)
if not isinstance(dates,(tuple,list)) or len(dates)!=2:st.info('Selecciona la fecha inicial y final.');st.stop()
start,end=dates;v=period(v,'fecha',start,end);cp=period(c,'fecha_emision',start,end);b=bills(cp);costs=period(c,'fecha_emision',c.fecha_emision.min() if len(c) else start,end);p,consumption=cost_analysis(v,rec,ing,costs,confirmed,target)
if page=='Reportes':reports.dashboard(v,b,ing,p,start,end,target)
elif page=='Ventas':reports.sales(v)
elif page=='Recetas':reports.recipes(p,rec,target,confirmed)
elif page=='Ingredientes':reports.inventory(ing,consumption,max(1,(end-start).days+1))
elif page=='Compras & Gastos':reports.purchases(b,cp)
elif page=='Proveedores':reports.suppliers(prov,b)
st.divider();st.caption('Con Sabor Peruano · Gestor CSP · Montos expresados en CLP')
