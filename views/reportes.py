import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from io import BytesIO
from src.ui import heading, cards, chart, table, download, RED, GREY
from src.kpis import low_stock, clp, pct, sales_products, df_ventas_por_hora, df_anillo_proveedores, df_barras_divergentes, df_margen_por_producto
from src.export import generar_reporte_excel, preparar_datos_reporte
from src.auth import require_auth


def _empty_state(msg):
    st.info(msg)


# ==================== EXPORTACIÓN A EXCEL ====================
def export_excel(v, b, ing, p, rec, prov, start, end, name):
    hojas = preparar_datos_reporte(v, b, ing, p, rec, prov, None, None, start, end)
    excel_bytes = generar_reporte_excel(hojas, name)
    st.download_button(
        label='Descargar informe Excel',
        data=excel_bytes,
        file_name=f'{name}.xlsx',
        mime='application/vnd.openpyxl-officedocument.spreadsheetml.sheet',
        key='dl_' + name,
        type='primary',
        use_container_width=True,
    )


# ==================== VISTAS DE REPORTES ====================
def dashboard_view(v, b, ing, p, start, end, target):
    from src.kpis import kpi_food_cost, kpi_stock_coverage
    heading('Reportes', 'Resumen de la actividad y alertas para tomar decisiones.')

    fc_val, fc_meta, fc_est = kpi_food_cost(p, target)
    dias_periodo = max(1, (end - start).days + 1)
    cov_val, cov_meta, cov_est = kpi_stock_coverage(ing, pd.DataFrame(), dias_periodo)

    kpi_items = [
        ('Food Cost', pct(fc_val) if fc_val is not None else 'N/D', f'Meta ≤ {fc_meta}%', fc_est),
        ('Cobertura stock (días)', str(cov_val) if cov_val is not None else 'N/D', f'Mínimo {fc_meta} días', cov_est),
        ('Ventas del período', clp(v.monto_venta.sum()), f'Período {start} a {end}', 'good'),
        ('Compras del período', clp(b.importe.sum()), 'Boletas emitidas', 'good'),
        ('Stock bajo', str(len(low_stock(ing))), 'Ingredientes activos', 'warn' if len(low_stock(ing)) else 'good'),
    ]

    for nombre, valor, nota, estado in kpi_items:
        css_class = 'good' if estado == 'good' else ('warn' if estado == 'warn' else 'bad')
        emoji = '✅' if estado == 'good' else ('⚠️' if estado == 'warn' else '❌')
        cards([(f'{emoji} {nombre}', valor, nota, css_class)])

    st.divider()

    if v.empty and b.empty and ing.empty:
        _empty_state('No hay datos cargados.')
        return

    col1, col2 = st.columns(2)

    with col1:
        with st.container(border=True):
            st.subheader('Ventas y compras')
            if v.empty:
                st.caption('Sin ventas.')
            else:
                s = v.groupby('fecha').monto_venta.sum().rename('Ventas')
                idx = pd.date_range(start, end)
                df = s.reindex(idx).fillna(0).rename_axis('Fecha').reset_index()
                df = df.melt('Fecha', var_name='Tipo', value_name='CLP')
                chart(px.bar(df, x='Fecha', y='CLP', color='Tipo', color_discrete_map={'Ventas': RED, 'Compras': GREY}))

    with col2:
        with st.container(border=True):
            st.subheader('Stock bajo')
            low = low_stock(ing)
            if low.empty:
                st.success('Sin alertas de stock.')
            else:
                table(low[['nombre_ingrediente', 'stock_actual', 'stock_minimo', 'unidad']].rename(columns={
                    'nombre_ingrediente': 'Ingrediente',
                    'stock_actual': 'Actual',
                    'stock_minimo': 'Mínimo',
                    'unidad': 'Unidad',
                }))

    st.subheader('Productos más vendidos')
    if v.empty:
        st.caption('Sin ventas.')
    else:
        top = sales_products(v).nlargest(10, 'unidades')
        chart(px.bar(top.sort_values('unidades'), x='unidades', y='nombre_producto', orientation='h',
                     color_discrete_sequence=[RED], labels={'unidades': 'Unidades', 'nombre_producto': 'Producto'}))


def sales_view(v):
    heading('Ventas', 'Consulta las ventas provenientes de FUDO.')
    cards([
        ('Ingresos', clp(v.monto_venta.sum()), 'Período seleccionado', 'good'),
        ('Unidades vendidas', int(v.cantidad.sum()), 'No equivale a número de pedidos', ''),
        ('Productos distintos', v.nombre_producto.nunique(), 'En el período', ''),
    ])
    col1, col2 = st.columns(2)
    with col1:
        st.subheader('Por origen')
        if v.empty:
            st.caption('Sin ventas.')
        else:
            chart(px.bar(v.groupby('origen', as_index=False).monto_venta.sum(), x='origen', y='monto_venta', color_discrete_sequence=[RED]))
    with col2:
        st.subheader('Medios de pago')
        if v.empty:
            st.caption('Sin ventas.')
        else:
            chart(px.pie(v.groupby('medio_pago', as_index=False).monto_venta.sum(), names='medio_pago', values='monto_venta', hole=.55,
                        color_discrete_sequence=[RED, GREY, '#80545E', '#DCA2AF', '#E9E2E5']))
    q = st.text_input('Buscar producto')
    if v.empty:
        st.info('Sin ventas para filtrar.')
    else:
        filtered = v[v.nombre_producto.str.contains(q, case=False, na=False, regex=False)]
        table(filtered)
    download('ventas', Ventas=v)


def recipes_view(p, rec, target, confirmed):
    heading('Recetas y rentabilidad', 'Analiza las recetas, los costos de ingredientes y las ventas relacionadas.')
    if not confirmed:
        st.info('Activa la confirmación de unidades y porciones en el menú lateral para calcular estimaciones de costo.')
    known = p[p.costo_estimado.notna()]
    cards([
        ('Recetas registradas', rec.cod_receta.nunique(), 'Catálogo disponible', ''),
        ('Productos costeados', len(known), f'De {len(p)} productos vendidos', ''),
        ('Sobre meta Food Cost', int((known.food_cost > target).sum()) if not known.empty else 0, f'Meta ≤ {target}%', 'warn' if (known.food_cost > target).sum() > 0 else 'good'),
    ])
    if not known.empty:
        st.subheader('Popularidad y margen por unidad')
        k = known[known.unidades > 0].copy()
        k['margen_unitario'] = k.margen_estimado / k.unidades
        if not k.empty:
            chart(px.scatter(k, x='margen_unitario', y='unidades', hover_name='nombre_producto', color_discrete_sequence=[RED],
                            labels={'margen_unitario': 'Margen unitario (CLP)', 'unidades': 'Unidades vendidas'}))
    st.subheader('Rentabilidad por producto')
    st.caption('Costo estimado con el último precio recibido. No es utilidad neta ni costo histórico. N/D = información insuficiente.')
    table(p.rename(columns={'food_cost': 'Food Cost (%)'}))
    with st.expander('Consultar ingredientes de las recetas'):
        table(rec)


def inventory_view(ing, consumption, days):
    heading('Ingredientes e inventario', 'Control de existencias y proyección orientativa de reposición.')
    low = low_stock(ing)
    cards([
        ('Ingredientes', len(ing), 'Catálogo disponible', ''),
        ('Stock bajo', len(low), 'Debajo del mínimo', 'warn' if len(low) else 'good'),
        ('Agotados', int((ing.stock_actual == 0).sum()), 'Incluye registros inactivos', ''),
    ])
    x = ing.merge(consumption, on='cod_ingrediente', how='left')
    x['consumo_diario_parcial'] = x.consumo_teorico / days
    x['dias_cobertura'] = x.stock_actual / x.consumo_diario_parcial.where(x.consumo_diario_parcial > 0)
    st.caption('Stock actual: última fotografía disponible. Consumo y proyección son parciales según recetas vinculadas.')
    table(x)
    download('inventario', Inventario=x)


def purchases_view(b, c):
    heading('Compras & Gastos', 'Consulta boletas, recepción y cuentas pendientes.')
    pending = b[~b.estado_pago.str.upper().eq('PAGADO')]
    cards([
        ('Compras registradas', clp(b.importe.sum()), 'Total de boletas o estimación por pedido', ''),
        ('Pendientes de pago', clp(pending.importe.sum()), 'No equivale a deuda vencida', 'warn'),
        ('Boletas', len(b), 'Sin duplicar detalles', ''),
    ])
    if b.empty:
        st.info('Sin boletas registradas.')
    else:
        table(b)
        selected = st.selectbox('Ver detalle de boleta', b.num_boleta.tolist())
        detalle = c[c.num_boleta == selected]
        if detalle.empty:
            st.caption('Sin detalle de productos.')
        else:
            table(detalle)
    download('compras', Boletas=b, Detalle=c)


def suppliers_view(prov, b):
    heading('Proveedores', 'Seguimiento de recepción de pedidos en el período.')
    if b.empty:
        summary = pd.DataFrame(columns=['rut_proveedor', 'pedidos', 'recibidos', 'cumplimiento'])
    else:
        x = b.assign(completo=b.estado_recepcion.str.upper().eq('RECIBIDO'))
        summary = x.groupby('rut_proveedor', as_index=False).agg(pedidos=('num_boleta', 'count'), recibidos=('completo', 'sum'))
        summary['cumplimiento'] = summary.recibidos / summary.pedidos * 100
    if not prov.empty:
        summary = prov[['rut_proveedor', 'nombre']].merge(summary, on='rut_proveedor', how='outer')
    st.caption('Recepción completa / total de boletas del período. No mide puntualidad.')
    table(summary if not summary.empty else pd.DataFrame())
    download('proveedores', Recepcion=summary)


# ==================== RENDER PRINCIPAL ====================
def render(v, b, ing, p, rec, prov, detalle_boleta, detalle_venta, start, end, target, consumption=None, confirmed=False):
    require_auth()
    if consumption is None:
        consumption = pd.DataFrame(columns=['cod_ingrediente', 'consumo_teorico'])
    from views.resumen_visual import dashboard as resumen_visual

    tab_names = ['Resumen (Dashboard)', 'Ventas', 'Recetas', 'Inventario', 'Compras', 'Proveedores', 'Exportar Excel']
    tabs = st.tabs(tab_names)

    with tabs[0]:
        resumen_visual(v, b, ing, p, start, end, target)

    with tabs[1]:
        sales_view(v)

    with tabs[2]:
        recipes_view(p, rec, target, confirmed)

    with tabs[3]:
        inventory_view(ing, consumption, max(1, (end-start).days+1))

    with tabs[4]:
        purchases_view(b, detalle_boleta if detalle_boleta is not None else pd.DataFrame(columns=['num_boleta']))

    with tabs[5]:
        suppliers_view(prov, b)

    with tabs[6]:
        st.subheader('Exportar informe a Excel')
        st.caption('Formato: una hoja por módulo (Ventas, Compras, Inventario, Recetas, Proveedores, Rentabilidad).')
        name = st.text_input('Nombre del archivo', value=f'Reporte_GestorCSP_{start}_a_{end}', key='excel_export_name')
        hojas = preparar_datos_reporte(v, b, ing, p, rec, prov, detalle_boleta, detalle_venta, start, end)
        total_rows = sum(len(df) for df in hojas.values() if df is not None)
        st.write(f'Total filas a exportar: {total_rows}')
        if total_rows > 0:
            st.download_button('Descargar informe Excel', generar_reporte_excel(hojas, name), file_name=f'{name}.xlsx', mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', key='dl_general_reportes')
        else:
            st.info('No hay datos para exportar en el período seleccionado.')