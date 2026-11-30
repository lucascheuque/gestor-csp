import unittest
from src.data import demo,empty
from src.kpis import bills,low_stock,cost_analysis,period
class TestKPI(unittest.TestCase):
    def test_demo(self):
        d=demo();self.assertEqual(d['ventas'].monto_venta.sum(),114300);self.assertEqual(len(bills(d['compras'])),3);self.assertEqual(len(low_stock(d['ingredientes'])),1)
        p,c=cost_analysis(d['ventas'],d['recetas'],d['ingredientes'],d['compras'],True);self.assertEqual(p.costo_estimado.notna().sum(),1);self.assertEqual(float(p.loc[p.nombre_producto=='Ají de gallina','costo_estimado'].iloc[0]),3190)
    def test_no_confirmation(self):
        d=demo();p,c=cost_analysis(d['ventas'],d['recetas'],d['ingredientes'],d['compras']);self.assertTrue(p.costo_estimado.isna().all());self.assertTrue(c.empty)
    def test_empty(self):
        d={k:empty(k) for k in demo()};p,c=cost_analysis(d['ventas'],d['recetas'],d['ingredientes'],d['compras'],True);self.assertTrue(p.empty);self.assertTrue(bills(d['compras']).empty)
