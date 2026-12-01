import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from src.ui import heading, cards, chart, RED, GREY, section, pct, clp
from views.resumen_visual import dashboard as resumen_visual
from src.kpis import (
    kpi_food_cost, kpi_stock_coverage, kpi_ventas, kpi_compras_pendientes,
    kpi_stock_bajo, kpi_estado, df_ventas_por_hora, df_funnel,
    df_anillo_proveedores, df_barras_divergentes, df_margen_por_producto,
    df_pareto_ingredientes, df_waterfall_stock, df_ingresos_por_origen,
    df_rubros_ingresos
)


def _empty_state(msg):
    st.info(msg)


def render(v, b, ing, p, consumption, start, end, target, c_detail=None, prov=None):
    modo = st.radio('Vista del dashboard', ['Resumen ejecutivo', 'Análisis avanzado'], horizontal=True, key='csp_dashboard_modo')
    if modo == 'Resumen ejecutivo':
        resumen_visual(v, b, ing, p, start, end, target)
        return
    heading('Análisis avanzado', 'Indicadores y gráficos especializados del negocio.')

    # ---------------- KPIs en tarjetas ----------------
    fc_val, fc_meta, fc_est = kpi_food_cost(p, target)
    dias_periodo = max(1, (end - start).days + 1)
    cov_val, cov_meta, cov_est = kpi_stock_coverage(ing, consumption, dias_periodo)
    vent_val, vent_meta, vent_est = kpi_ventas(v)
    pend_val, pend_meta, pend_est = kpi_compras_pendientes(b)
    bajo_val, bajo_meta, bajo_est = kpi_stock_bajo(ing)

    kpi_items = []
    for nombre, valor, nota, estado in [
        ('Food Cost', pct(fc_val) if fc_val is not None else 'N/D', f'Meta ≤ {fc_meta}%', fc_est),
        ('Cobertura stock (días)', str(cov_val) if cov_val is not None else 'N/D', f'Mínimo {cov_meta} días', cov_est),
        ('Ventas del período', clp(vent_val), f'Período {start} a {end}', vent_est),
        ('Compras pendientes de pago', clp(pend_val), 'Sin meta (control de caja)', pend_est),
        ('Ingredientes con stock bajo', str(bajo_val), 'Debajo del mínimo', bajo_est),
    ]:
        css_class = estado if estado in ('good', 'warn', 'bad') else ''
        if nombre == 'Ventas del período':
            css_class = ''  # no se definió una meta de ventas
        if nombre == 'Ingredientes con stock bajo' and ing.empty:
            valor, css_class = 'N/D', ''
        kpi_items.append((nombre, valor, nota, css_class))

    cards(kpi_items)

    st.divider()

    # ---------------- Gráficos innovadores ----------------
    if v.empty and b.empty and ing.empty:
        _empty_state('No hay datos cargados. Importe un Excel de entrada o conecte a Supabase.')
        return

    col1, col2 = st.columns(2)

    with col1:
        with st.container(border=True):
            st.subheader('Embudo: Ingreso → Costo → Margen')
            fun = df_funnel(p)
            if fun.empty:
                st.caption('Sin datos de costo para mostrar el embudo.')
            else:
                fig = go.Figure(go.Funnel(
                    y=fun.etapa,
                    x=fun.valor,
                    textposition='inside',
                    textinfo='value+percent initial',
                    marker=dict(color=[RED, '#80545E', GREY]),
                    connector=dict(line=dict(color='#E9E2E5', dash='dot')),
                ))
                fig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor='white', plot_bgcolor='white', font=dict(color='#282326'))
                chart(fig)

    with col2:
        with st.container(border=True):
            st.subheader('Consumo teórico por ingrediente')
            pareto_df = ing.merge(consumption, on='cod_ingrediente', how='inner')
            pareto_df = pareto_df[pareto_df.consumo_teorico > 0].copy()
            if pareto_df.empty:
                st.caption('Sin datos para análisis Pareto.')
            else:
                unidad = st.selectbox('Unidad de consumo', sorted(pareto_df.unidad.unique()), key='csp_consumo_unidad')
                datos = pareto_df[pareto_df.unidad.eq(unidad)].sort_values('consumo_teorico', ascending=False)
                fig = px.bar(datos.head(15), x='consumo_teorico', y='nombre_ingrediente', orientation='h',
                             color_discrete_sequence=[RED], labels={'consumo_teorico': f'Consumo ({unidad})', 'nombre_ingrediente': 'Ingrediente'})
                fig.update_yaxes(autorange='reversed')
                chart(fig)

    col3, col4 = st.columns(2)

    with col3:
        with st.container(border=True):
            st.subheader('Estado actual del inventario')
            if ing.empty:
                st.caption('Sin datos de inventario.')
            else:
                activos = ing[ing.activo.str.lower().isin(['1', '1.0', 'true', 'sí', 'si', 's'])]
                critico = activos.stock_actual.eq(0)
                bajo = activos.stock_actual.lt(activos.stock_minimo) & ~critico
                resumen = pd.DataFrame({'Estado': ['Agotado', 'Bajo mínimo', 'Suficiente'], 'Ingredientes': [int(critico.sum()), int(bajo.sum()), int((~critico & ~bajo).sum())]})
                chart(px.bar(resumen, x='Estado', y='Ingredientes', color='Estado', color_discrete_map={'Agotado': RED, 'Bajo mínimo': '#DDA45C', 'Suficiente': '#408D79'}))

    with col4:
        with st.container(border=True):
            st.subheader('Rubros de ingresos (estimados)')
            st.caption('Clasificación orientativa por nombre del producto.')
            rubros_df = df_rubros_ingresos(v)
            if rubros_df.empty or rubros_df.ingresos.sum() <= 0:
                st.caption('Sin datos de ventas.')
            else:
                fig = px.treemap(rubros_df, path=['rubro'], values='ingresos',
                                color='rubro',
                                color_discrete_map={
                                    'BEBIDAS': RED, 'ENTRANTE': '#FF7F50',
                                    'PLATO PRINCIPAL': '#2A9D8F', 'POSTRE': '#9B5DE5', 'PLATO': '#F15BB5'
                                })
                fig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10))
                chart(fig)

    col5, col6 = st.columns(2)

    with col5:
        with st.container(border=True):
            st.subheader('Ventas por hora del día')
            hv = df_ventas_por_hora(v)
            if hv.empty or 'hora_venta' not in v.columns or not v.hora_venta.dropna().ne(0).any():
                st.caption('No se puede distinguir la hora real de venta con las fechas disponibles.')
            else:
                pivot = hv.pivot(index='dia_semana', columns='hora', values='monto_venta').fillna(0)
                orden = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
                pivot = pivot.reindex([d for d in orden if d in pivot.index])
                fig = px.imshow(
                    pivot, text_auto='.0f', aspect='auto',
                    color_continuous_scale=[[0, '#FAF9FA'], [0.5, '#F9E9ED'], [1, RED]],
                    labels=dict(x='Hora', y='Día', color='CLP'),
                )
                fig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor='white', plot_bgcolor='white', font=dict(color='#282326'))
                chart(fig)

    with col6:
        with st.container(border=True):
            st.subheader('Compras por proveedor')
            anillo = df_anillo_proveedores(b, prov if prov is not None else pd.DataFrame())
            if anillo.empty:
                st.caption('Sin datos de compras.')
            else:
                fig = px.pie(
                    anillo, values='importe', names='nombre', hole=0.55,
                    color_discrete_sequence=[RED, '#80545E', '#DCA2AF', '#E9E2E5', GREY],
                )
                fig.update_traces(textposition='inside', textinfo='percent+label')
                fig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor='white', plot_bgcolor='white', font=dict(color='#282326'), legend=dict(orientation='h', y=-0.2))
                chart(fig)

    col7, col8 = st.columns(2)

    with col7:
        with st.container(border=True):
            st.subheader('Desviación: pedido vs recibido')
            div = df_barras_divergentes(c_detail if c_detail is not None else b)
            if div.empty:
                st.caption('Sin datos de detalle de boletas.')
            else:
                fig = go.Figure()
                fig.add_trace(go.Bar(x=div.nombre_ingrediente, y=div.cantidad_pedida, name='Pedido', marker_color=GREY))
                fig.add_trace(go.Bar(x=div.nombre_ingrediente, y=div.cantidad_recibida, name='Recibido', marker_color=RED))
                fig.update_layout(barmode='group', height=320, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor='white', plot_bgcolor='white', font=dict(color='#282326'), legend=dict(orientation='h', y=1.1))
                fig.update_xaxes(tickangle=45)
                chart(fig)

    with col8:
        with st.container(border=True):
            st.subheader('Top 10 productos por margen estimado')
            marg = df_margen_por_producto(p)
            if marg.empty:
                st.caption('Sin datos de rentabilidad (active confirmación de unidades).')
            else:
                fig = px.bar(
                    marg, x='margen_estimado', y='nombre_producto', orientation='h',
                    color=marg.margen_estimado,
                    color_continuous_scale=[[0, RED], [0.5, '#F9E9ED'], [1, '#2A9D8F']],
                    labels={'margen_estimado': 'Margen estimado (CLP)', 'nombre_producto': 'Producto'},
                )
                fig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor='white', plot_bgcolor='white', font=dict(color='#282326'), showlegend=False)
                chart(fig)

    st.divider()
    st.caption('Con Sabor Peruano · Gestor CSP · Con datos del grupo 12')


def clp(x):
    return 'N/D' if pd.isna(x) else '$' + f'{x:,.0f}'.replace(',', '.')

def pct(x):
    return 'N/D' if pd.isna(x) else f'{x:.1f}%'.replace('.', ',')