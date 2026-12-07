"""Headless regression tests for v0.8 runtime and plotting helpers."""
import ast
from pathlib import Path
from types import SimpleNamespace
import threading
import time
import unittest

import numpy as np

from common.runtime_v08 import RecentBuffer, Playback, BrokerSession
from common.plot_math_v08 import trace, finite_runs, data_xrange, data_yrange, clamp_view, zoom_view, nearest_point


def row(stamp="2014-02-13T00:00:00", value=4., metric="temperature"):
    return {"metric":metric,"observed_at":stamp,"value":value,
            "quality_flag":"missing" if value is None else "valid"}


class FakeInfo:
    def __init__(self, rc=0, immediate=True):
        self.rc = rc
        self.immediate = immediate

    def is_published(self):
        return self.immediate

    def wait_for_publish(self, timeout=None):
        time.sleep(min(timeout or .001,.005))


class FakeClient:
    def __init__(self, rc=0, immediate=True, connected=True):
        self.rc,self.immediate,self.connected = rc,immediate,connected
        self.sent = []
        self.closed = []

    def is_connected(self):
        return self.connected

    def publish(self, topic, payload, qos, retain):
        self.sent.append((topic,payload,qos,retain))
        return FakeInfo(self.rc,self.immediate)

    def disconnect(self):
        self.closed.append("disconnect")

    def loop_stop(self):
        self.closed.append("loop_stop")


class RuntimeTests(unittest.TestCase):
    def test_recent_duplicate_and_missing(self):
        b=RecentBuffer(2)
        self.assertTrue(b.receive(row()))
        self.assertFalse(b.receive(row(value=8)))
        self.assertTrue(b.receive(row("2014-02-13T00:10:00",None)))
        s=b.snapshot()
        self.assertEqual((s["total"],s["duplicates"],s["missing"]),(3,1,1))
        self.assertEqual(s["series"]["temperature"][0][1],4.)
        self.assertIsNone(b.snapshot(s["revision"]))
        b.receive(row("2014-02-13T00:20:00",6))
        self.assertEqual(len(b.snapshot()["series"]["temperature"]),2)

    def test_recent_concurrent_and_clear(self):
        b=RecentBuffer(2000)
        rows=[row(f"2014-02-13T00:{i//60:02d}:{i%60:02d}",i) for i in range(180)]
        threads=[threading.Thread(target=lambda part=part:[b.receive(x) for x in part])
                 for part in (rows[:90],rows[90:])]
        for t in threads:t.start()
        for t in threads:t.join()
        self.assertEqual(b.snapshot()["total"],180)
        self.assertEqual(len(b.snapshot()["series"]["temperature"]),180)
        b.clear()
        self.assertEqual(b.snapshot()["total"],0)

    def test_ack_qos_and_progress(self):
        p=Playback()
        rows=[row()]*4
        c=FakeClient()
        p.begin(4)
        r=p.run(rows,c,lambda r:("topic","payload"),0)
        self.assertEqual(r["ack"],4)
        self.assertEqual(p.progress(),(4,4))
        self.assertTrue(all(item[2:]==(1,False) for item in c.sent))

    def test_publish_error_not_acknowledged(self):
        p=Playback()
        p.begin(2)
        r=p.run([row()]*2,FakeClient(rc=4),lambda r:("t","p"),0)
        self.assertEqual(r["ack"],0)
        self.assertIn("rc=4",r["error"])

    def test_disconnected_stops(self):
        p=Playback()
        p.begin(1)
        r=p.run([row()],FakeClient(connected=False),lambda r:("t","p"),0)
        self.assertEqual(r["ack"],0)
        self.assertIn("断开",r["error"])

    def test_inflight_stop_and_timeout(self):
        p=Playback()
        p.begin(1)
        c=FakeClient(immediate=False)
        timer=threading.Timer(.035,p.stop)
        timer.start()
        try:
            r=p.run([row()],c,lambda r:("t","p"),0,timeout=1)
        finally:
            timer.cancel()
            timer.join()
        self.assertTrue(r["stopped"])
        self.assertEqual(r["ack"],0)
        p.begin(1)
        r=p.run([row()],FakeClient(immediate=False),lambda r:("t","p"),0,timeout=.025)
        self.assertIn("超时",r["error"])

    def test_pause_and_resume(self):
        p=Playback()
        p.begin(2)
        p.pause_flag.set()
        c=FakeClient()
        results=[]
        t=threading.Thread(target=lambda:results.append(p.run([row()]*2,c,lambda r:("t","p"),0)))
        t.start()
        try:
            time.sleep(.06)
            self.assertEqual(len(c.sent),0)
            p.pause_flag.clear()
            t.join(2)
            self.assertFalse(t.is_alive())
            self.assertEqual(results[0]["ack"],2)
        finally:
            p.stop()
            t.join(2)

    def test_stop_detaches_client_before_native_callback(self):
        session=BrokerSession()
        c=FakeClient()
        session._client=c
        session._phase="ready"
        session.stop()
        self.assertIsNone(session.client())
        self.assertEqual(session.state().phase,"offline")
        self.assertEqual(c.closed,["disconnect","loop_stop"])
        session._update(c,"ready","late callback")
        self.assertEqual(session.state().phase,"offline")


class PlotMathTests(unittest.TestCase):
    def test_finite_runs_preserve_gaps(self):
        self.assertEqual(finite_runs([False,True,True,False,True]),[(1,3),(4,5)])
        self.assertEqual(finite_runs([]),[])

    def test_trace_order_and_band_alignment(self):
        t=trace("interval",[3,1,2],[30,10,20],"#111","band",[31,11,21])
        np.testing.assert_array_equal(t.x,[1,2,3])
        np.testing.assert_array_equal(t.y,[10,20,30])
        np.testing.assert_array_equal(t.upper,[11,21,31])
        with self.assertRaises(ValueError):
            trace("bad",[1],[1,2],"#111")

    def test_zoom_clamp_and_reset(self):
        d=(0.,100.)
        z=zoom_view(d,d,.5,.25)
        self.assertEqual(z,(12.5,62.5))
        self.assertEqual(clamp_view((-25.,25.),d),(0.,50.))
        self.assertEqual(zoom_view(z,d,4,.5),d)

    def test_y_range_includes_interval_and_missing_values(self):
        t=trace("interval",[0,1,2],[1,np.nan,3],"#111","band",[5,np.nan,6])
        low,high=data_yrange([t],data_xrange([t]))
        self.assertLess(low,1)
        self.assertGreater(high,6)
        self.assertEqual(data_yrange([], (0.,1.)),(0.,1.))

    def test_nearest_ignores_missing_and_interval(self):
        a=trace("A",[0,1,2],[1,np.nan,3],"#111")
        band=trace("band",[0,1,2],[0,0,0],"#222","band",[5,5,5])
        h=nearest_point([a,band],1.9,3.1,2.,4.,(0,2))
        self.assertEqual(h[1:4],("A",2.,3.))
        self.assertIsNone(nearest_point([a],1,2,1,1,(.9,1.1)))


class QtStaticRegressionTests(unittest.TestCase):
    def test_no_shadowing_known_native_methods(self):
        base=Path(__file__).resolve().parents[1]
        reserved={"metric","paintEngine","event","eventFilter","connect","disconnect",
                  "paintEvent","closeEvent","showEvent","resizeEvent","sizeHint","width",
                  "height","rect","parent","children","layout","update","repaint","window",
                  "setVisible","objectName","font","style","thread","signalsBlocked"}
        for name in ("common/gui_v08.py","common/plot_v08.py","publisher/gui.py",
                     "subscriber/gui.py","analysis/gui.py"):
            tree=ast.parse((base/name).read_text(encoding="utf-8"))
            attributes={n.attr for n in ast.walk(tree) if isinstance(n,ast.Attribute)
                        and isinstance(n.value,ast.Name) and n.value.id=="self"
                        and isinstance(n.ctx,ast.Store)}
            self.assertFalse(attributes & reserved,(name,attributes & reserved))
            for node in ast.walk(tree):
                if isinstance(node,ast.FunctionDef):
                    self.assertNotIn(node.name,{"connect","disconnect","metric"},name)


if __name__ == "__main__":
    unittest.main()
