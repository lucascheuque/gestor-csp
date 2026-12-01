import pandas as pd
import plotly.express as px
import streamlit as st
from src.kpis import clp,pct,low_stock,sales_products
from src.ui import heading,cards,chart,table,download,RED,GREY,section,stock_alerts,insight

def dashboard(v,b,ing,p,start,end,target):
    heading('Panel de gestión','Tu restaurante en una mirada: ventas, costos y necesidades de reposición.')
    low=low_stock(ing);known=p[p.costo_estimado.notna()];total=v.monto_venta.sum();covered=known.ingresos.sum();fc=known.costo_estimado.sum()/covered*100 if covered>0 else float('nan')
    section('Resumen del período',f'{start:%d/%m/%Y} — {end:%d/%m/%Y} · Montos en CLP')
    cards([('Ventas del período',clp(total),'Ingresos registrados','','sales'),('Compras del período',clp(b.importe.sum()),'Boletas emitidas; no son egresos de caja','','wallet'),('Stock bajo',len(low) if not ing.empty else 'N/D','Ingredientes activos','warn' if len(low) else '','stock'),('Food Cost estimado',pct(fc),f'Meta ≤ {target}% · solo platos costeados','warn' if fc>target else '','target'),('Cobertura de costeo',pct(covered/total*100 if total>0 else float('nan')),'Ingresos con costo estimado','','doc')])
    a,c=st.columns([2,1])
    with a:
        with st.container(border=True):
            section('Ventas y compras','Evolución de los montos registrados')
            if v.empty and b.empty:st.info('No hay ventas ni compras para este período.')
            else:
                sales=v.groupby('fecha').monto_venta.sum().rename('Ventas');g=b.groupby('fecha_emision').importe.sum().rename('Compras');idx=pd.date_range(start,end);freq='D' if len(idx)<=60 else 'MS'
                df=pd.concat([sales,g],axis=1).reindex(idx).fillna(0).resample(freq).sum().rename_axis('Fecha').reset_index().melt('Fecha',var_name='Tipo',value_name='CLP')
                fig=px.bar(df,x='Fecha',y='CLP',color='Tipo',barmode='group',color_discrete_map={'Ventas':RED,'Compras':GREY},labels={'CLP':'Monto (CLP)'})
                fig.update_traces(hovertemplate='%{x|%d/%m/%Y}<br>$%{y:,.0f}<extra>%{fullData.name}</extra>');fig.update_yaxes(tickprefix='$',tickformat=',.0f');fig.update_xaxes(tickformat='%d/%m' if freq=='D' else '%m/%Y',title=None);chart(fig,310)
    with c:
        with st.container(border=True):
            section('Alertas de stock','Ingredientes que necesitan reposición')
            stock_alerts(low,not ing.empty)
    a,c=st.columns([1.5,1])
    with a:
        with st.container(border=True):
            section('Productos más vendidos','Ranking por unidades, no por ingresos')
            top=sales_products(v).nlargest(7,'unidades').sort_values('unidades')
            if top.empty:st.info('No hay ventas para construir el ranking.')
            else:
                fig=px.bar(top,x='unidades',y='nombre_producto',orientation='h',color_discrete_sequence=[RED],labels={'unidades':'Unidades','nombre_producto':'Producto'},text='unidades');fig.update_traces(textposition='auto');fig.update_yaxes(title=None,gridcolor='rgba(0,0,0,0)');chart(fig,320)
    with c:
        with st.container(border=True):
            section('Prioridades de gestión','Sugerencias según los datos disponibles')
            if len(low):insight('Revisar reposición',f'{len(low)} ingrediente(s) activo(s) bajo el mínimo. Consulta Inventario.','stock')
            elif not ing.empty:insight('Stock sin alertas','No se detectan ingredientes activos bajo su mínimo.','stock')
            else:insight('Inventario sin datos','Importa el catálogo para detectar necesidades de reposición.','stock')
            if pd.isna(fc):insight('Costeo pendiente','Confirma unidades y porciones en el menú lateral y revisa los datos de compras y recetas.','target')
            elif fc>target:insight('Food Cost sobre la meta',f'{pct(fc)} frente al objetivo de {target}%. Revisa el margen de las recetas.','target')
            else:insight('Food Cost dentro de meta',f'{pct(fc)} en los productos costeados; revisa también la cobertura de costeo.','target')
    download('reporte_general',Ventas=v,Compras=b,Stock_bajo=low,Rentabilidad=p)
