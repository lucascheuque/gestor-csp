from pathlib import Path
from io import BytesIO
import pandas as pd
import requests

ROOT=Path(__file__).resolve().parents[1]
COLS={
 'ventas':'fecha nombre_producto cantidad monto_venta medio_pago origen'.split(),
 'compras':'num_boleta rut_proveedor fecha_emision estado_pago estado_recepcion nombre_ingrediente cantidad_pedida cantidad_recibida precio_unitario'.split(),
 'ingredientes':'cod_ingrediente nombre_ingrediente stock_actual unidad stock_minimo activo disponible preparable'.split(),
 'recetas':'cod_receta nombre_receta cod_ingrediente cantidad unidad'.split(),
 'proveedores':'rut_proveedor nombre telefono direccion email activo disponible'.split(),
}
SHEETS={'ventas':'Entrada_Ventas','compras':'Entrada_Compras_Gastos','ingredientes':'Catálogo_Ingredientes','recetas':'Recetas_Cocina','proveedores':'Proveedores'}
NUM={'ventas':['cantidad','monto_venta'],'compras':['cantidad_pedida','cantidad_recibida','precio_unitario'],'ingredientes':['stock_actual','stock_minimo'],'recetas':['cantidad'],'proveedores':[]}
DATES={'ventas':'fecha','compras':'fecha_emision'}

def normalize(df,kind):
    df=df.copy().dropna(how='all');df.columns=[str(c).strip() for c in df.columns]
    # Adaptación de las dos versiones del catálogo y de la planilla original.
    if kind in ('ingredientes','recetas') and 'unidad' not in df and 'cod_unidad' in df:
        df['unidad']=df['cod_unidad']
    if kind=='ingredientes':
        if 'preparable' not in df and 'preparado' in df:df['preparable']=df['preparado']
        if 'disponible' not in df:df['disponible']=''
        if 'activo' not in df:df['activo']=''  # no asumir que está activo
    if kind=='proveedores':
        for c in ['telefono','direccion','email','activo','disponible']:
            if c not in df:df[c]=''
    if kind=='ventas' and 'origen' not in df:df['origen']='Sin informar'
    missing=set(COLS[kind])-set(df.columns)
    if missing:raise ValueError(f'{kind}: faltan columnas {", ".join(sorted(missing))}')
    for c in NUM[kind]:
        df[c]=pd.to_numeric(df[c],errors='coerce')
        if df[c].isna().any() or (df[c]<0).any():raise ValueError(f'{kind}: {c} debe ser numérico y no negativo')
    if kind in DATES:
        c=DATES[kind]
        dt_series = pd.to_datetime(df[c], errors='coerce')
        if dt_series.isna().any():raise ValueError(f'{kind}: fecha inválida')
        # Preservar hora para análisis de horarios
        if kind == 'ventas':
            if 'hora_venta' not in df:
                df['hora_venta'] = dt_series.dt.hour
        df[c] = dt_series.dt.normalize()
    for c in COLS[kind]:
        if c not in NUM[kind] and c!=DATES.get(kind):df[c]=df[c].fillna('').astype(str).str.strip()
    for c in {'ventas':['nombre_producto'],'compras':['num_boleta','rut_proveedor','nombre_ingrediente'],'ingredientes':['cod_ingrediente','nombre_ingrediente','unidad'],'recetas':['cod_receta','nombre_receta','cod_ingrediente','unidad'],'proveedores':['rut_proveedor']}[kind]:
        if df[c].eq('').any():raise ValueError(f'{kind}: {c} obligatorio')
    if kind=='ingredientes' and df.cod_ingrediente.duplicated().any():raise ValueError('Códigos de ingredientes repetidos')
    return df

def empty(kind):return normalize(pd.DataFrame(columns=COLS[kind]),kind)
def demo():
    return {k:normalize(pd.read_csv(ROOT/'data/demo'/f'{k}.csv',dtype=str),k) if (ROOT/'data/demo'/f'{k}.csv').exists() else empty(k) for k in COLS}

def workbook(raw):
    book=pd.ExcelFile(BytesIO(raw)); out={}
    for k,s in SHEETS.items():
        if s in book.sheet_names:out[k]=normalize(pd.read_excel(book,sheet_name=s,header=3,dtype=str),k)
    if not out:raise ValueError('No se encontraron hojas del formato del grupo 12.')
    return out

def sales_file(raw,name):
    if name.lower().endswith('.csv'):df=pd.read_csv(BytesIO(raw),sep=None,engine='python',dtype=str)
    else:
        book=pd.ExcelFile(BytesIO(raw));df=pd.read_excel(book,sheet_name='Entrada_Ventas',header=3,dtype=str) if 'Entrada_Ventas' in book.sheet_names else pd.read_excel(book,dtype=str)
    return normalize(df,'ventas')

def login(url,key,email,password):
    r=requests.post(url.rstrip('/')+'/auth/v1/token',params={'grant_type':'password'},headers={'apikey':key},json={'email':email,'password':password},timeout=20)
    if not r.ok:raise ValueError('Inicio de sesión rechazado. Comprueba tus credenciales de Supabase Auth.')
    return r.json()['access_token']

def get_table(url,key,token,table,fields,order):
    rows=[];start=0
    while True:
        r=requests.get(url.rstrip('/')+'/rest/v1/'+table,headers={'apikey':key,'Authorization':'Bearer '+token,'Range':f'{start}-{start+499}','Range-Unit':'items'},params={'select':fields,'order':order},timeout=30)
        if not r.ok:raise ValueError(f'No se pudo consultar {table} (HTTP {r.status_code}). Comprueba sesión y políticas RLS.')
        batch=r.json();rows.extend(batch)
        if not batch or len(batch)<500:break
        start+=len(batch)
    return pd.DataFrame(rows,columns=fields.split(','))

def supabase_data(url,key,token):
    def get(t,f,o):return get_table(url,key,token,t,f,o)
    ing=get('ingredientes',','.join(COLS['ingredientes']),'cod_ingrediente')
    rec=get('receta',','.join(COLS['recetas']),'id_receta')
    prov=get('proveedores',','.join(COLS['proveedores']),'rut_proveedor')
    cal=get('dim_calendario','dim_id,fecha','dim_id')
    v=get('ventas','v_id,dim_id,tipo_venta,cod_receta,cod_ingrediente,cantidad,monto_venta,medio_pago,origen','v_id').merge(cal,on='dim_id',how='left')
    v['nombre_producto']=v.cod_receta.map(rec.drop_duplicates('cod_receta').set_index('cod_receta').nombre_receta).fillna(v.cod_ingrediente.map(ing.set_index('cod_ingrediente').nombre_ingrediente)).fillna('Producto sin vincular')
    b=get('boleta','num_boleta,rut_proveedor,fecha_emision,estado_pago,estado_recepcion,total','num_boleta')
    d=get('detalle_boleta','id_detalle,num_boleta,cod_ingrediente,cantidad_pedida,cantidad_recibida,precio_unitario,subtotal','id_detalle')
    c=d.merge(b,on='num_boleta',how='left').merge(ing[['cod_ingrediente','nombre_ingrediente']],on='cod_ingrediente',how='left')
    return {k:normalize(x,k) for k,x in [('ventas',v),('compras',c),('ingredientes',ing),('recetas',rec),('proveedores',prov)]}
