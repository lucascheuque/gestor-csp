import pandas as pd
import numpy as np

def clp(x):return 'N/D' if pd.isna(x) else '$'+f'{x:,.0f}'.replace(',','.')
def pct(x):return 'N/D' if pd.isna(x) else f'{x:.1f}%'.replace('.',',')
def period(df,col,start,end):return df.loc[df[col].between(pd.Timestamp(start),pd.Timestamp(end))].copy()
def low_stock(ing):return ing.loc[ing.activo.str.lower().isin(['1','1.0','true','sí','si']) & (ing.stock_actual<ing.stock_minimo)].copy()
def bills(c):
    if c.empty:return pd.DataFrame(columns=['num_boleta','rut_proveedor','fecha_emision','estado_pago','estado_recepcion','importe'])
    c=c.copy();c['estimado']=c.cantidad_pedida*c.precio_unitario
    b=c.groupby('num_boleta',as_index=False).agg(rut_proveedor=('rut_proveedor','first'),fecha_emision=('fecha_emision','first'),estado_pago=('estado_pago','first'),estado_recepcion=('estado_recepcion','first'),importe=('estimado','sum'))
    if 'total' in c:b['importe']=b.num_boleta.map(c.drop_duplicates('num_boleta').set_index('num_boleta').total.astype(float))
    return b

def sales_products(v):return v.groupby('nombre_producto',as_index=False).agg(unidades=('cantidad','sum'),ingresos=('monto_venta','sum')).sort_values('ingresos',ascending=False)
def unit(u):
    u=str(u).lower().strip();return {'g':('masa',1),'kg':('masa',1000),'ml':('volumen',1),'l':('volumen',1000),'unidad':('unidad',1),'unidades':('unidad',1),'und':('unidad',1)}.get(u,(None,np.nan))
def cost_analysis(v,rec,ing,compras,confirmed=False,food_target=35):
    # Latest received purchase, not historic COGS. No cost if a component is missing.
    products=sales_products(v); costs={}; consumption={}; mapped=set()
    if not confirmed:
        products['costo_estimado']=np.nan;products['food_cost']=np.nan;products['margen_estimado']=np.nan;return products, pd.DataFrame(columns=['cod_ingrediente','consumo_teorico'])
    catalog=ing.set_index('cod_ingrediente'); names=ing.drop_duplicates('nombre_ingrediente').set_index('nombre_ingrediente').cod_ingrediente
    c=compras.loc[compras.cantidad_recibida>0].sort_values('fecha_emision').copy()
    c['code']=c.nombre_ingrediente.map(names)
    for _,r in c.iterrows():
        code=r['code']
        if pd.isna(code) or code not in catalog.index:continue
        u=catalog.loc[code,'unidad'];dim,f=unit(u)
        purchase_u=r.get('unidad_compra','')
        if not purchase_u or pd.isna(purchase_u):purchase_u={'masa':'kg','volumen':'l','unidad':'unidad'}.get(dim,'')
        d,pf=unit(purchase_u)
        if dim is not None and d==dim:costs[code]=r.precio_unitario*f/pf
    recipes={n:g for n,g in rec.groupby('nombre_receta')}; direct=ing.loc[ing.preparable.str.lower().isin(['0','0.0','false','no'])].drop_duplicates('nombre_ingrediente').set_index('nombre_ingrediente').cod_ingrediente
    for ix,r in products.iterrows():
        name=r.nombre_producto;parts=[]
        if name in recipes:
            for _,line in recipes[name].iterrows():
                code=line.cod_ingrediente
                if code not in catalog.index:parts.append((code,np.nan));continue
                d,f=unit(line.unidad);d2,f2=unit(catalog.loc[code,'unidad']);parts.append((code,line.cantidad*f/f2 if d is not None and d==d2 else np.nan))
        elif name in direct:parts=[(direct[name],1)]
        valid=bool(parts) and all(pd.notna(q) and code in catalog.index for code,q in parts)
        if valid:
            mapped.add(name)
            for code,q in parts:consumption[code]=consumption.get(code,0)+q*r.unidades
        cost=sum(costs[code]*q*r.unidades for code,q in parts) if valid and all(code in costs for code,q in parts) else np.nan
        products.loc[ix,'costo_estimado']=cost
    if 'costo_estimado' not in products:products['costo_estimado']=np.nan
    products['food_cost']=products.costo_estimado.div(products.ingresos.where(products.ingresos>0))*100
    products['margen_estimado']=products.ingresos-products.costo_estimado
    return products,pd.DataFrame(list(consumption.items()),columns=['cod_ingrediente','consumo_teorico'])


def kpi_food_cost(p, target=35):
    """Food Cost agregado: costo estimado / ingresos × 100. Retorna (valor, meta, estado)."""
    known = p[p.costo_estimado.notna() & (p.ingresos > 0)]
    if known.empty:
        return None, target, 'neutral'
    total_costo = known.costo_estimado.sum()
    total_ingresos = known.ingresos.sum()
    fc = total_costo / total_ingresos * 100
    estado = 'good' if fc <= target else ('warn' if fc <= target * 1.15 else 'bad')
    return round(fc, 1), target, estado


def kpi_stock_coverage(ing, consumption, days, min_days=7):
    """Días promedio de cobertura de stock: stock / consumo diario. Retorna (días, meta, estado)."""
    if ing.empty or consumption is None or consumption.empty:
        return None, min_days, 'neutral'
    x = ing.merge(consumption, on='cod_ingrediente', how='left')
    x['consumo_diario'] = x.consumo_teorico / days
    x['dias_cobertura'] = x.stock_actual / x.consumo_diario.where(x.consumo_diario > 0)
    validos = x[x.dias_cobertura.notna() & (x.dias_cobertura > 0)]
    if validos.empty:
        return None, min_days, 'neutral'
    promedio = validos.dias_cobertura.mean()
    estado = 'good' if promedio >= min_days else ('warn' if promedio >= min_days * 0.7 else 'bad')
    return round(promedio, 1), min_days, estado


def kpi_ventas(v, meta_mensual=None):
    """Ventas totales del período. Retorna (monto, meta, estado)."""
    if v.empty:
        return 0, meta_mensual or 0, 'neutral'
    total = v.monto_venta.sum()
    meta = meta_mensual or total
    estado = 'good' if total >= meta else ('warn' if total >= meta * 0.85 else 'bad')
    return total, meta, estado


def kpi_compras_pendientes(b):
    """Monto de compras pendientes de pago. Retorna (monto, 0, estado)."""
    if b.empty:
        return 0, 0, 'good'
    pending = b[~b.estado_pago.str.upper().eq('PAGADO')]
    monto = pending.importe.sum() if 'importe' in pending.columns else 0
    estado = 'good' if monto == 0 else ('warn' if monto <= b.importe.sum() * 0.3 else 'bad')
    return monto, 0, estado


def kpi_stock_bajo(ing):
    """Cantidad de ingredientes con stock bajo. Retorna (cantidad, 0, estado)."""
    if ing.empty:
        return 0, 0, 'good'
    low = ing.loc[ing.stock_actual < ing.stock_minimo]
    cantidad = len(low)
    estado = 'good' if cantidad == 0 else ('warn' if cantidad <= 3 else 'bad')
    return cantidad, 0, estado


def kpi_estado(estado):
    """Mapea estado a clase CSS y emoji."""
    return {
        'good': ('good', '✅'),
        'warn': ('warn', '⚠️'),
        'bad': ('bad', '❌'),
        'neutral': ('', 'ℹ️'),
    }.get(estado, ('', 'ℹ️'))


def df_ventas_por_hora(v):
    """Ventas por hora del día para mapa de calor."""
    if v.empty:
        return pd.DataFrame()
    v = v.copy()
    # Usar columna de hora pre-calculada si existe
    if 'hora_venta' in v.columns:
        v['hora'] = v['hora_venta']
    else:
        v['fecha'] = pd.to_datetime(v['fecha'])
        v['hora'] = v['fecha'].dt.hour
    if 'fecha' in v.columns and hasattr(v['fecha'].iloc[0] if len(v) > 0 else None, 'day_name'):
        v['dia_semana'] = v['fecha'].dt.day_name() if hasattr(v['fecha'].dt, 'day_name') else v['fecha'].apply(lambda x: pd.Timestamp(x).day_name() if pd.notna(x) else 'Desconocido')
    elif 'hora' in v.columns:
        # Si no hay día, usar un día por defecto para el heatmap
        v['dia_semana'] = 'Venta'
    else:
        v['dia_semana'] = 'Venta'
    return v.groupby(['dia_semana', 'hora'], as_index=False).monto_venta.sum()


def df_funnel(p):
    """Datos para gráfico de embudo: Ingreso → Costo → Margen."""
    known = p[p.costo_estimado.notna() & (p.ingresos > 0)]
    if known.empty:
        return pd.DataFrame()
    ingreso = known.ingresos.sum()
    costo = known.costo_estimado.sum()
    margen = ingreso - costo
    return pd.DataFrame({
        'etapa': ['Ingresos', 'Costo ingredientes', 'Margen estimado'],
        'valor': [ingreso, costo, margen],
    })


def df_anillo_proveedores(b, prov):
    """Compras por proveedor para gráfico anillo."""
    if b.empty:
        return pd.DataFrame()
    x = b.groupby('rut_proveedor', as_index=False).importe.sum()
    if not prov.empty:
        x = x.merge(prov[['rut_proveedor', 'nombre']], on='rut_proveedor', how='left')
        x['nombre'] = x['nombre'].fillna(x['rut_proveedor'])
    else:
        x['nombre'] = x['rut_proveedor']
    return x


def df_barras_divergentes(c):
    """Pedido vs recibido por ingrediente para barras divergentes."""
    if c.empty:
        return pd.DataFrame()
    if 'cod_ingrediente' not in c.columns:
        return pd.DataFrame()
    x = c.groupby('cod_ingrediente', as_index=False).agg(
        cantidad_pedida=('cantidad_pedida', 'sum'),
        cantidad_recibida=('cantidad_recibida', 'sum'),
        nombre_ingrediente=('nombre_ingrediente', 'first'),
    )
    x['desvio'] = x.cantidad_recibida - x.cantidad_pedida
    return x.sort_values('desvio')


def df_margen_por_producto(p):
    """Margen estimado por producto para barras horizontales."""
    known = p[p.margen_estimado.notna()].copy()
    if known.empty:
        return pd.DataFrame()
    return known.sort_values('margen_estimado', ascending=True).tail(10)


def df_pareto_ingredientes(ing, consumption):
    """Pareto: 20% ingredientes = 80% consumo teorico."""
    if ing.empty:
        return pd.DataFrame()
    x = ing.merge(consumption, on='cod_ingrediente', how='left')
    x['consumo'] = x.consumo_teorico.fillna(0)
    if x.consumo.sum() == 0:
        return pd.DataFrame()
    x = x.sort_values('consumo', ascending=False)
    x['pct_acum'] = x.consumo / x.consumo.sum() * 100
    x['cum'] = x.pct_acum.cumsum()
    x['is_80_percent'] = x.cum <= 80
    return x[x['is_80_percent']]


def df_waterfall_stock(ing):
    """Waterfall: Estado actual de stock por ingrediente."""
    if ing.empty:
        return pd.DataFrame()
    x = ing.copy()
    x['nivel'] = x.apply(
        lambda r: 'CRITICO' if r['stock_actual'] == 0 else
                  'BAJO' if r['stock_actual'] < r['stock_minimo'] else
                  'ADECUADO' if r['stock_actual'] >= r['stock_minimo'] * 1.5 else 'MARGO',
        axis=1
    )
    return x.groupby('nivel').agg(
        ingredientes=('cod_ingrediente', 'count'),
        stock_total=('stock_actual', 'sum'),
        stock_minimo=('stock_minimo', 'sum')
    ).reset_index()


def df_ingresos_por_origen(v):
    """Distribución de ingresos por origen (Sala, Terraza, Delivery)."""
    if v.empty:
        return pd.DataFrame()
    return v.groupby('origen', as_index=False).agg(
        unidades=('cantidad', 'sum'),
        ingresos=('monto_venta', 'sum')
    ).sort_values('ingresos', ascending=False)


def df_rubros_ingresos(v):
    """Ingresos por categoría de producto (PLATO vs PRODUCTO)."""
    if v.empty:
        return pd.DataFrame()
    x = v.copy()
    
    # Palabras clave para clasificación
    BEBIDAS_KEYWORDS = ['COLA', 'JUGO', 'INCA', 'SPRITE', 'COCACOLA', 'REFRESCO', 'BEBIDA']
    ENTRANTE_KEYWORDS = ['ENCEPHALO', 'ENSALADA', 'CAUSA', 'SAMON', 'CEVICHE', 'TIRADITO']
    PLATO_PRINCIPAL_KEYWORDS = ['LOMO', 'SALADO', 'ARROZ', 'POLLO', 'PESCADO', 'RES', 'CERDO']
    POSTRE_KEYWORDS = ['POSTRE', 'MOSSSE', 'TARTA', 'PASTEL', 'GELATINA', 'HELADO']
    
    def clasificar_rubro(n):
        n_upper = str(n).upper()
        for kw in BEBIDAS_KEYWORDS:
            if kw in n_upper:
                return 'BEBIDAS'
        for kw in ENTRANTE_KEYWORDS:
            if kw in n_upper:
                return 'ENTRANTE'
        for kw in PLATO_PRINCIPAL_KEYWORDS:
            if kw in n_upper:
                return 'PLATO PRINCIPAL'
        for kw in POSTRE_KEYWORDS:
            if kw in n_upper:
                return 'POSTRE'
        return 'PLATO'  # Default para platos como "Lomo saltado", "Ají de gallina"
    
    x['rubro'] = x['nombre_producto'].apply(clasificar_rubro)
    return x.groupby('rubro', as_index=False).agg(
        unidades=('cantidad', 'sum'),
        ingresos=('monto_venta', 'sum')
    ).sort_values('ingresos', ascending=False)


def df_costos_por_grupo(v, ing, rec):
    """Costos agrupados por tipo de ingrediente (masa, volumen, unidad)."""
    if v.empty or ing.empty:
        return pd.DataFrame()
    x = v[v.nombre_producto.notna()].copy()
    x['tipo'] = x['nombre_producto'].apply(
        lambda n: 'PREPARABLE' if n in rec['nombre_receta'].unique() else
                  'DIRECTO'
    )
    cost_data = []
    for _, r in x.iterrows():
        name = r['nombre_producto']
        if name in rec['nombre_receta'].unique():
            recipe_rows = rec[rec['nombre_receta'] == name]
            for _, line in recipe_rows.iterrows():
                ing_row = ing[ing['cod_ingrediente'] == line['cod_ingrediente']]
                if not ing_row.empty:
                    cost_data.append({
                        'producto': name,
                        'tipo': 'PREPARABLE',
                        'costo_estimado': line['cantidad'] * 1000  # Aproximado
                    })
    if cost_data:
        return pd.DataFrame(cost_data)
    return pd.DataFrame(columns=['producto', 'tipo', 'costo_estimado'])
