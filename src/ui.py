from html import escape
from io import BytesIO
import pandas as pd
import plotly.express as px
import streamlit as st
RED='#B62F46'; GREY='#C8BEC2'


def clp(x):
    return 'N/D' if pd.isna(x) else '$' + f'{x:,.0f}'.replace(',', '.')

def pct(x):
    return 'N/D' if pd.isna(x) else f'{x:.1f}%'.replace('.', ',')
def heading(title,description):
    st.markdown('<div class="csp-eyebrow">Gestor CSP · Gestión de restaurante</div>',unsafe_allow_html=True)
    st.title(title);st.caption(description)
def cards(items):
    markup=''.join(f'<div class="csp-kpi {style}"><small>{escape(str(name))}</small><strong>{escape(str(value))}</strong><span>{escape(str(note))}</span></div>' for name,value,note,style in items)
    st.markdown('<div class="csp-kpis">'+markup+'</div>',unsafe_allow_html=True)
def chart(fig):
    fig.update_layout(height=330,margin=dict(l=10,r=10,t=20,b=20),legend_title_text='',paper_bgcolor='white',plot_bgcolor='white',font=dict(color='#282326'),legend=dict(orientation='h',y=1.1));fig.update_yaxes(gridcolor='#E9E2E5');st.plotly_chart(fig,use_container_width=True,config={'displayModeBar':False})
def table(df):st.dataframe(df,hide_index=True,use_container_width=True)
def download(name,**frames):
    buf=BytesIO()
    with pd.ExcelWriter(buf,engine='openpyxl') as w:
        for sheet,frame in frames.items():
            safe=frame.copy()
            for c in safe.select_dtypes(include=['object','string']):safe[c]=safe[c].map(lambda v:"'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v)
            safe.to_excel(w,sheet_name=sheet[:31],index=False)
    st.download_button('Descargar informe Excel',buf.getvalue(),file_name=name+'.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',key='dl_'+name)
