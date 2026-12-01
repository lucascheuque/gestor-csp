import unittest
from src.data import demo,empty
from src.kpis import bills,low_stock,cost_analysis,period
from src.kpis import (
    df_pareto_ingredientes, df_waterfall_stock, df_ingresos_por_origen,
    df_rubros_ingresos, df_ventas_por_hora
)

class TestKPI(unittest.TestCase):
    def test_demo(self):
        d=demo();self.assertEqual(d['ventas'].monto_venta.sum(),114300);self.assertEqual(len(bills(d['compras'])),3);self.assertEqual(len(low_stock(d['ingredientes'])),1)
        p,c=cost_analysis(d['ventas'],d['recetas'],d['ingredientes'],d['compras'],True);self.assertEqual(p.costo_estimado.notna().sum(),1);self.assertEqual(float(p.loc[p.nombre_producto=='Ají de gallina','costo_estimado'].iloc[0]),3190)
    def test_no_confirmation(self):
        d=demo();p,c=cost_analysis(d['ventas'],d['recetas'],d['ingredientes'],d['compras']);self.assertTrue(p.costo_estimado.isna().all());self.assertTrue(c.empty)
    def test_empty(self):
        d={k:empty(k) for k in demo()};p,c=cost_analysis(d['ventas'],d['recetas'],d['ingredientes'],d['compras'],True);self.assertTrue(p.empty);self.assertTrue(bills(d['compras']).empty)
    
    def test_pareto_ingredientes(self):
        d=demo()
        p,c=cost_analysis(d['ventas'],d['recetas'],d['ingredientes'],d['compras'],True)
        pareto = df_pareto_ingredientes(d['ingredientes'], c)
        self.assertFalse(pareto.empty)
        self.assertIn('nombre_ingrediente', pareto.columns)
    
    def test_waterfall_stock(self):
        d=demo()
        waterfall = df_waterfall_stock(d['ingredientes'])
        self.assertFalse(waterfall.empty)
        self.assertIn('nivel', waterfall.columns)
        self.assertIn('ingredientes', waterfall.columns)
    
    def test_ingresos_por_origen(self):
        d=demo()
        origen = df_ingresos_por_origen(d['ventas'])
        self.assertFalse(origen.empty)
        self.assertIn('origen', origen.columns)
        self.assertIn('ingresos', origen.columns)
    
    def test_ventas_por_hora(self):
        d=demo()
        por_hora = df_ventas_por_hora(d['ventas'])
        self.assertFalse(por_hora.empty)
        self.assertIn('hora', por_hora.columns)
        self.assertIn('dia_semana', por_hora.columns)
    
    def test_rubros_ingresos(self):
        d=demo()
        rubros = df_rubros_ingresos(d['ventas'])
        self.assertFalse(rubros.empty)
        self.assertIn('rubro', rubros.columns)
