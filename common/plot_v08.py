"""Interactive QWidget charts using QPainter, with no QGraphicsScene or OpenGL."""
from datetime import datetime, timedelta
import math

import numpy as np
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QPolygonF, QFont
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSizePolicy

from common.gui_v08 import button
from common.plot_math_v08 import (
    trace, finite_runs, data_xrange, data_yrange, zoom_view, clamp_view, nearest_point,
)


class ChartCanvas(QWidget):
    def __init__(self, title, time_axis=False, x_title="", show_legend=True):
        super().__init__()
        self.plot_title = title
        self.time_axis = time_axis
        self.x_title = x_title
        self.show_legend = show_legend
        self.traces = []
        self.domain = (0., 1.)
        self.view_x = self.domain
        self.auto_follow = True
        self.mouse_xy = None
        self.drag_start = None
        self.drag_view = None
        self.setMouseTracking(True)
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_traces(self, traces, reset=False):
        self.traces = list(traces)
        self.domain = data_xrange(self.traces)
        if self.time_axis:
            xs = [t.x[np.isfinite(t.x)] for t in self.traces]
            values = np.concatenate(xs) if xs else np.array([])
            if not values.size:
                self.domain = (0., 3600.)
            elif float(values.min()) == float(values.max()):
                center = float(values[0])
                self.domain = (center-1800.,center+1800.)
        if reset or self.auto_follow:
            self.view_x = self.domain
            self.auto_follow = True
        else:
            self.view_x = clamp_view(self.view_x, self.domain)
        self.update()

    def reset_view(self):
        self.view_x = self.domain
        self.auto_follow = True
        self.update()

    def zoom_by(self, factor, anchor=.5):
        self.view_x = zoom_view(self.view_x, self.domain, factor, anchor)
        self.auto_follow = self.view_x == self.domain
        self.update()

    def plot_rect(self):
        top = 44 if self.show_legend else 30
        bottom = 39 if self.x_title else 27
        return QRectF(72, top, max(1, self.width()-94),
                      max(1, self.height()-top-bottom))

    def x_string(self, value, precise=False):
        if not self.time_axis:
            return f"{value:.4g}"
        try:
            d = datetime(1970, 1, 1) + timedelta(seconds=float(value))
        except (ValueError, OverflowError):
            return "—"
        if precise:
            return d.strftime("%Y-%m-%d %H:%M")
        span = self.view_x[1]-self.view_x[0]
        return d.strftime("%m-%d %H:%M" if span <= 4*86400 else "%Y-%m-%d")

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            self.paint_chart(painter)
        finally:
            painter.end()

    def paint_chart(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.fillRect(self.rect(), QColor("#FFFFFF"))
        box = self.plot_rect()
        xlo, xhi = self.view_x
        ylo, yhi = data_yrange(self.traces, self.view_x)
        xspan, yspan = xhi-xlo, yhi-ylo
        def pt(x, y):
            return QPointF(box.left()+(x-xlo)/xspan*box.width(),
                           box.bottom()-(y-ylo)/yspan*box.height())
        p.setPen(QColor("#20354A"))
        p.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        p.drawText(QPointF(12, 20), self.plot_title)
        p.setFont(QFont("Segoe UI", 8))
        p.setPen(QColor("#667D8F"))
        # Separate compact legend row.
        if self.show_legend:
            lx = 12.
            for t in self.traces:
                p.setPen(QPen(QColor(t.color), 3))
                p.drawLine(QPointF(lx, 32), QPointF(lx+11, 32))
                p.setPen(QColor("#486378"))
                p.drawText(QPointF(lx+15, 35), t.name)
                lx += 23 + p.fontMetrics().horizontalAdvance(t.name)
        p.setPen(QPen(QColor("#E6EDF2"), 1))
        tick_count = 5 if self.show_legend else 4
        for i in range(tick_count):
            frac = i/(tick_count-1)
            x = box.left()+frac*box.width()
            y = box.bottom()-frac*box.height()
            p.setPen(QPen(QColor("#E6EDF2"), 1))
            p.drawLine(QPointF(x, box.top()), QPointF(x, box.bottom()))
            p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
            p.setPen(QColor("#637B8D"))
            yt = f"{ylo+frac*yspan:.5g}"
            p.drawText(QPointF(box.left()-8-p.fontMetrics().horizontalAdvance(yt), y+3), yt)
            xt = self.x_string(xlo+frac*xspan)
            width = p.fontMetrics().horizontalAdvance(xt)
            tx = max(3., min(x-width/2, self.width()-width-3.))
            p.drawText(QPointF(tx, box.bottom()+15), xt)
        if self.x_title:
            p.drawText(QPointF(max(3., (self.width()-p.fontMetrics().horizontalAdvance(self.x_title))/2),
                               self.height()-4), self.x_title)
        p.setPen(QPen(QColor("#C7D5E1"), 1))
        p.drawRect(box)
        if not any(np.isfinite(t.y).any() for t in self.traces):
            p.setPen(QColor("#8699A9"))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, "No valid observations")
            return
        p.save()
        try:
            p.setClipRect(box)
            # Render bands first, then point/line series.
            for t in sorted(self.traces, key=lambda q: q.kind != "band"):
                good = np.isfinite(t.x) & np.isfinite(t.y)
                if t.kind == "band":
                    good &= np.isfinite(t.upper)
                    color = QColor(t.color)
                    color.setAlpha(42)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(color)
                    for a, b in finite_runs(good):
                        if b-a < 2:
                            continue
                        points = [pt(x, y) for x,y in zip(t.x[a:b],t.y[a:b])]
                        points += [pt(x, y) for x,y in zip(t.x[a:b][::-1],t.upper[a:b][::-1])]
                        p.drawPolygon(QPolygonF(points))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                elif t.kind == "scatter":
                    color = QColor(t.color)
                    color.setAlpha(105)
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(color)
                    for x,y in zip(t.x[good],t.y[good]):
                        if xlo <= x <= xhi:
                            p.drawEllipse(pt(x,y), 2., 2.)
                    p.setBrush(Qt.BrushStyle.NoBrush)
                else:
                    p.setPen(QPen(QColor(t.color), 1.65))
                    for a,b in finite_runs(good):
                        if b-a == 1:
                            p.drawEllipse(pt(t.x[a],t.y[a]), 1.8, 1.8)
                        else:
                            p.drawPolyline(QPolygonF([pt(x,y) for x,y in zip(t.x[a:b],t.y[a:b])]))
        finally:
            p.restore()
        if self.mouse_xy is not None and box.contains(self.mouse_xy):
            mx = xlo+(self.mouse_xy.x()-box.left())/box.width()*xspan
            my = yhi-(self.mouse_xy.y()-box.top())/box.height()*yspan
            hit = nearest_point(self.traces,mx,my,xspan,yspan,self.view_x)
            if hit is not None:
                _,name,x,y,color = hit
                q = pt(x,y)
                if box.contains(q):
                    p.setPen(QPen(QColor("#9CB0C0"),1,Qt.PenStyle.DashLine))
                    p.drawLine(QPointF(q.x(),box.top()),QPointF(q.x(),box.bottom()))
                    p.setPen(QPen(QColor(color),2))
                    p.drawEllipse(q,3.5,3.5)
                    caption = f"{name}  |  {self.x_string(x, True)}  |  {y:.5g}"
                    tw = p.fontMetrics().horizontalAdvance(caption)+16
                    tx = max(box.left(),min(q.x()+10,box.right()-tw))
                    badge = QRectF(tx,box.top()+4,tw,22)
                    p.fillRect(badge,QColor("#EFF5F8"))
                    p.setPen(QColor("#20354A"))
                    p.drawText(QPointF(tx+8,box.top()+19),caption)

    def wheelEvent(self, event):
        box = self.plot_rect()
        if not self.traces or not box.contains(event.position()):
            event.ignore()
            return
        delta = event.angleDelta().y()
        if delta:
            anchor = (event.position().x()-box.left())/box.width()
            self.zoom_by(.8**(delta/120), anchor)
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.plot_rect().contains(event.position()):
            self.drag_start = event.position().x()
            self.drag_view = self.view_x
            event.accept()

    def mouseMoveEvent(self, event):
        self.mouse_xy = event.position()
        if self.drag_start is not None and self.drag_view is not None:
            span = self.drag_view[1]-self.drag_view[0]
            shift = -(event.position().x()-self.drag_start)/self.plot_rect().width()*span
            self.view_x = clamp_view((self.drag_view[0]+shift,self.drag_view[1]+shift),self.domain)
            self.auto_follow = self.view_x == self.domain
        self.update()

    def mouseReleaseEvent(self, event):
        self.drag_start = self.drag_view = None
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self.reset_view()
        event.accept()

    def leaveEvent(self, event):
        self.mouse_xy = None
        self.drag_start = self.drag_view = None
        self.update()


class PlotPanel(QWidget):
    def __init__(self, title, time_axis=False, x_title="", compact=False):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(2)
        self.canvas = ChartCanvas(title,time_axis,x_title,show_legend=not compact)
        if not compact:
            tools = QHBoxLayout()
            hint = QLabel("滚轮缩放 · 拖动平移 · 悬停读数")
            hint.setObjectName("cardDetail")
            tools.addWidget(hint,1)
            for caption, action in [
                ("放大",lambda: self.canvas.zoom_by(.65)),
                ("缩小",lambda: self.canvas.zoom_by(1.5)),
                ("复位",self.canvas.reset_view),
            ]:
                b = button(caption,"secondary")
                b.setMinimumHeight(15)
                b.setStyleSheet("padding:3px 9px;font-size:11px;")
                b.clicked.connect(action)
                tools.addWidget(b)
            layout.addLayout(tools)
        layout.addWidget(self.canvas,1)

    def set_traces(self, traces, reset=False):
        self.canvas.set_traces(traces, reset)
