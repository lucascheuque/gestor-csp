import pandas as pd
import plotly.express as px
import streamlit as st
from src.kpis import clp,pct,low_stock,sales_products
from src.ui import heading,cards,chart,table,download,RED,GREY,section,stock_alerts,insight

def dashboard(v,b,ing,p,start,end,target):
    heading('Panel de gestión','Tu restaurante en una mirada: ventas, costos y necesidades de reposición.')
    low=low_stock(ing);known=p[p.costo_estimado.notna()];total=v.monto_venta.sum();covered=known.ingresos.sum();fc=known.costo_estimado.sum()/covered*100 if covered>0 else float('nan')
    section('Resumen del período',f'{start:%d/%m/%Y} — {end:%d/%m/%Y} · Montos en CLP')
    cards([('Ventas del período',clp(total),'Ingresos registrados','good','sales'),('Compras del período',clp(b.importe.sum()),'Boletas emitidas; no son egresos de caja','','wallet'),('Stock bajo',len(low) if not ing.empty else 'N/D','Ingredientes activos','warn' if len(low) else '','stock'),('Food Cost estimado',pct(fc),f'Meta ≤ {target}% · solo platos costeados','warn' if fc>target else '','target'),('Cobertura de costeo',pct(covered/total*100 if total>0 else float('nan')),'Ingresos con costo estimado','','doc')])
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
            if len(low):insight('Revisar reposición',f'{len(low)} ingrediente(s) activo(s) bajo el mínimo. Consulta Ingredientes.','stock')
            elif not ing.empty:insight('Stock sin alertas','No se detectan ingredientes activos bajo su mínimo.','stock')
            else:insight('Inventario sin datos','Importa el catálogo para detectar necesidades de reposición.','stock')
            if pd.isna(fc):insight('Costeo pendiente','Confirma unidades y porciones en Configuración y revisa los datos de compras y recetas.','target')
            elif fc>target:insight('Food Cost sobre la meta',f'{pct(fc)} frente al objetivo de {target}%. Revisa el margen de las recetas.','target')
            else:insight('Food Cost dentro de meta',f'{pct(fc)} en los productos costeados; revisa también la cobertura de costeo.','target')
    download('reporte_general',Ventas=v,Compras=b,Stock_bajo=low,Rentabilidad=p)

def sales(v):
    heading('Ventas','Consulta las ventas provenientes de FUDO. No se registran ventas nuevas aquí.')
    cards([('Ingresos',clp(v.monto_venta.sum()),'Período seleccionado','good'),('Unidades vendidas',int(v.cantidad.sum()),'No equivale a número de pedidos',''),('Productos distintos',v.nombre_producto.nunique(),'En el período','')])
    a,b=st.columns(2)
    with a:
        st.subheader('Por origen');chart(px.bar(v.groupby('origen',as_index=False).monto_venta.sum(),x='origen',y='monto_venta',color_discrete_sequence=[RED]))
    with b:
        st.subheader('Medios de pago');chart(px.pie(v.groupby('medio_pago',as_index=False).monto_venta.sum(),names='medio_pago',values='monto_venta',hole=.55,color_discrete_sequence=[RED,GREY,'#80545E','#DCA2AF','#E9E2E5']))
    q=st.text_input('Buscar producto');filtered=v[v.nombre_producto.str.contains(q,case=False,regex=False)];table(filtered);download('ventas',Ventas=filtered)

def recipes(p,rec,target,confirmed):
    heading('Recetas y rentabilidad','Analiza las recetas, los costos de ingredientes y las ventas relacionadas.')
    if not confirmed:st.info('Activa la confirmación de unidades y porciones en el menú lateral para calcular estimaciones de costo.')
    known=p[p.costo_estimado.notna()];cards([('Recetas registradas',rec.cod_receta.nunique(),'Catálogo disponible',''),('Productos costeados',len(known),f'De {len(p)} productos vendidos',''),('Sobre meta Food Cost',int((known.food_cost>target).sum()),f'Meta ≤ {target}%','warn')])
    if not known.empty:
        st.subheader('Popularidad y margen por unidad');k=known[known.unidades>0].copy();k['margen_unitario']=k.margen_estimado/k.unidades
        if not k.empty:chart(px.scatter(k,x='margen_unitario',y='unidades',hover_name='nombre_producto',color_discrete_sequence=[RED],labels={'margen_unitario':'Margen unitario estimado (CLP)','unidades':'Unidades vendidas'}))
    st.subheader('Rentabilidad por producto');st.caption('Costo estimado con el último precio recibido hasta el cierre del período. No es utilidad neta ni costo histórico. N/D indica información insuficiente.');table(p.rename(columns={'food_cost':'Food Cost (%)'}))
    with st.expander('Consultar ingredientes de las recetas'):table(rec)
    download('recetas',Rentabilidad=p,Recetas=rec)

def inventory(ing,consumption,days):
    heading('Ingredientes e inventario','Control de existencias y proyección orientativa de reposición.')
    low=low_stock(ing);cards([('Ingredientes',len(ing),'Catálogo disponible',''),('Stock bajo',len(low),'Debajo del mínimo','warn'),('Agotados',int((ing.stock_actual==0).sum()),'Incluye registros inactivos','')]);x=ing.merge(consumption,on='cod_ingrediente',how='left');x['consumo_diario_parcial']=x.consumo_teorico/days;x['dias_cobertura']=x.stock_actual/x.consumo_diario_parcial.where(x.consumo_diario_parcial>0)
    st.caption('Stock actual: última fotografía disponible, no stock histórico. Consumo y proyección son parciales según las recetas vinculadas; no descuentan stock ni consideran mermas.');table(x);download('inventario',Inventario=x)

def purchases(b,c):
    heading('Compras & Gastos','Consulta boletas, recepción y cuentas pendientes.')
    pending=b[~b.estado_pago.str.upper().eq('PAGADO')];cards([('Compras registradas',clp(b.importe.sum()),'Total de boletas o estimación por pedido',''),('Pendientes de pago',clp(pending.importe.sum()),'No equivale a deuda vencida','warn'),('Boletas',len(b),'Sin duplicar detalles','')]);table(b)
    if len(b):
        selected=st.selectbox('Ver detalle de boleta',b.num_boleta.tolist());table(c[c.num_boleta==selected]);
    download('compras',Boletas=b,Detalle=c)

def suppliers(prov,b):
    heading('Proveedores','Seguimiento de recepción de pedidos en el período.')
    if b.empty:summary=pd.DataFrame(columns=['rut_proveedor','pedidos','recibidos','cumplimiento'])
    else:
        x=b.assign(completo=b.estado_recepcion.str.upper().eq('RECIBIDO'));summary=x.groupby('rut_proveedor',as_index=False).agg(pedidos=('num_boleta','count'),recibidos=('completo','sum'));summary['cumplimiento']=summary.recibidos/summary.pedidos*100
    if not prov.empty:summary=prov[['rut_proveedor','nombre']].merge(summary,on='rut_proveedor',how='outer')
    st.caption('Recepción completa / total de boletas del período. No mide puntualidad; no existe fecha comprometida en el esquema.');table(summary);download('proveedores',Recepcion=summary)
