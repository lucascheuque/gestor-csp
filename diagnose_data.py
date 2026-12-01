#!/usr/bin/env python
"""
Script de diagnóstico para verificar datos y KPIs en el Gestor CSP.
Ejecutar con: python diagnose_data.py
"""

import pandas as pd
import numpy as np
from src.data import demo

def diagnose():
    print("=" * 60)
    print("DIAGNÓSTICO DE DATOS - Gestor CSP")
    print("=" * 60)
    
    # Cargar datos demo
    print("\n1. CARGANDO DATOS DEMO...")
    try:
        d = demo()
        print("   OK - Datos cargados exitosamente")
    except Exception as e:
        print(f"   ERROR: {e}")
        return
    
    # Verificar ventas
    print("\n2. VENTAS:")
    v = d['ventas']
    print(f"   - Filas: {len(v)}")
    print(f"   - Columnas: {list(v.columns)}")
    if not v.empty:
        print(f"   - Total ingresos: ${v.monto_venta.sum():,.0f}")
        print(f"   - Productos únicos: {v.nombre_producto.nunique()}")
        print(f"   - Origenes: {v['origen'].unique().tolist()}")
    
    # Verificar compras
    print("\n3. COMPRAS:")
    c = d['compras']
    print(f"   - Filas: {len(c)}")
    print(f"   - Columnas: {list(c.columns)}")
    if 'cod_ingrediente' in c.columns:
        print(f"   - Ingredientes con datos: {c['cod_ingrediente'].nunique()}")
    else:
        print("   - ADVERTENCIA: No hay columna cod_ingrediente")
    
    # Verificar ingredientes
    print("\n4. INGREDIENTES:")
    ing = d['ingredientes']
    print(f"   - Filas: {len(ing)}")
    print(f"   - Columnas: {list(ing.columns)}")
    if not ing.empty:
        print(f"   - Stock total: {ing.stock_actual.sum():,.0f}")
        print(f"   - Stock bajo: {len(ing[ing.stock_actual < ing.stock_minimo])}")
        print(f"   - Preparables: {len(ing[ing.preparable.str.upper().isin(['S','SI','SÍ','TRUE','1'])])}")
        print(f"   - No preparables: {len(ing[~ing.preparable.str.upper().isin(['S','SI','SÍ','TRUE','1'])])}")
    
    # Verificar recetas
    print("\n5. RECETAS:")
    rec = d['recetas']
    print(f"   - Filas: {len(rec)}")
    print(f"   - Recetas únicas: {rec['nombre_receta'].unique().tolist()}")
    
    # Verificar proveedores
    print("\n6. PROVEEDORES:")
    prov = d['proveedores']
    print(f"   - Filas: {len(prov)}")
    
    # Simular cost_analysis
    print("\n7. ANÁLISIS DE COSTOS:")
    from src.kpis import cost_analysis, sales_products, period
    v_period = v  # Supongamos que estamos en el rango completo
    cp = c.copy() if not c.empty else pd.DataFrame()
    b = pd.DataFrame(columns=['num_boleta','rut_proveedor','fecha_emision','estado_pago','estado_recepcion','importe']) if cp.empty else cp.groupby('num_boleta').agg(
        rut_proveedor=('rut_proveedor','first'),
        fecha_emision=('fecha_emision','first'),
        estado_pago=('estado_pago','first'),
        estado_recepcion=('estado_recepcion','first'),
        importe=('cantidad_recibida','sum')
    ).reset_index()
    
    costs = c
    confirmed = True
    target = 35
    
    p, consumption = cost_analysis(v, rec, ing, costs, confirmed, target)
    
    print(f"   - Productos con costo estimado: {p.costo_estimado.notna().sum()}")
    print(f"   - Consumption DataFrame vacío: {consumption.empty}")
    if not consumption.empty:
        print(f"   - Columnas en consumption: {list(consumption.columns)}")
        print(f"   - Ingredientes con consumo: {len(consumption)}")
    else:
        print("   - ADVERTENCIA: consumption está vacío")
        print(f"   - Esto afecta df_pareto_ingredientes()")
    
    # Probar funciones de KPIs
    print("\n8. PRUEBA DE FUNCIONES DE KPIs:")
    from src.kpis import (
        df_pareto_ingredientes, df_waterfall_stock, df_ingresos_por_origen,
        df_rubros_ingresos, df_ventas_por_hora
    )
    
    # Pareto
    pareto = df_pareto_ingredientes(ing, consumption)
    print(f"   - df_pareto_ingredientes: {len(pareto)} filas")
    if not pareto.empty:
        print(f"     Columnas: {list(pareto.columns)}")
    
    # Waterfall
    waterfall = df_waterfall_stock(ing)
    print(f"   - df_waterfall_stock: {len(waterfall)} filas")
    if not waterfall.empty:
        print(f"     Columnas: {list(waterfall.columns)}")
    
    # Ingresos por origen
    origen = df_ingresos_por_origen(v)
    print(f"   - df_ingresos_por_origen: {len(origen)} filas")
    if not origen.empty:
        print(f"     Origenes: {origen['origen'].unique().tolist()}")
    
    # Rubros
    rubros = df_rubros_ingresos(v)
    print(f"   - df_rubros_ingresos: {len(rubros)} filas")
    if not rubros.empty:
        print(f"     Rubros: {rubros['rubro'].unique().tolist()}")
    
    # Ventas por hora
    vporhora = df_ventas_por_hora(v)
    print(f"   - df_ventas_por_hora: {len(vporhora)} filas")
    if not vporhora.empty:
        print(f"     Horas: {sorted(vporhora['hora'].unique())}")
    
    print("\n" + "=" * 60)
    print("DIAGNOSTICO COMPLETO")
    print("=" * 60)
    
    # Resumen
    issues = []
    if consumption.empty:
        issues.append("- consumption está vacío (afecta Pareto)")
    if pareto.empty:
        issues.append("- df_pareto_ingredientes devuelve vacío")
    if v.empty:
        issues.append("- ventas está vacío")
    
    if issues:
        print("\nPROBLEMAS IDENTIFICADOS:")
        for i in issues:
            print(f"  {i}")
    else:
        print("\n[TODO OK] Todos los KPIs tienen datos")

if __name__ == "__main__":
    diagnose()