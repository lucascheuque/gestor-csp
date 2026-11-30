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
    recipes={n:g for n,g in rec.groupby('nombre_receta')}; direct=ing.loc[ing.preparado.str.lower().isin(['0','0.0','false','no'])].drop_duplicates('nombre_ingrediente').set_index('nombre_ingrediente').cod_ingrediente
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
