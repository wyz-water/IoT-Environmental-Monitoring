
from collections import deque
from datetime import datetime

import pyqtgraph as pg

from PySide6.QtWidgets import (
    QLabel,
    QPlainTextEdit,
    QHBoxLayout,
)

from common.gui_v04 import (
    Window,
    run,
    COLORS,
    NAMES,
    UNITS,
    pressure_to_hpa,
)


class Subscriber(Window):

    def __init__(self):
        super().__init__("环境监测 · 实时监测中心")

        # MQTT connection
        self.connect_button.clicked.connect(
            lambda: self.connect_mqtt(True)
        )

        self.events.message.connect(self.update_record)

        # Store recent data
        self.series = {
            metric: deque(maxlen=500)
            for metric in COLORS
        }

        self.labels = {}
        self.curves = {}

        # --------------------------------------------------
        # 1. Environmental indicator cards
        # --------------------------------------------------

        cards = QHBoxLayout()

        for metric, color in COLORS.items():

            label = QLabel(
                NAMES[metric] + "  — " + UNITS[metric]
            )

            label.setStyleSheet(
                f"background:white;"
                f"color:{color};"
                "padding:16px;"
                "font-size:20px;"
                "font-weight:bold;"
            )

            self.labels[metric] = label
            cards.addWidget(label)

        self.body.addLayout(cards)

        # --------------------------------------------------
        # 2. Real-time monitoring charts
        # --------------------------------------------------

        for metric, color in COLORS.items():

            plot = pg.PlotWidget(
                background="w",
                axisItems={
                    "bottom": pg.DateAxisItem(utcOffset=0)
                }
            )

            # Important:
            # Disable automatic SI prefix conversion.
            # Otherwise pressure values around 1000 hPa
            # may be displayed as 1.000 kPa.

            left_axis = plot.getAxis("left")
            left_axis.enableAutoSIPrefix(False)

            # Set axis title and original measurement unit
            plot.setLabel(
                "left",
                NAMES[metric],
                units=UNITS[metric]
            )

            plot.showGrid(
                x=True,
                y=True,
                alpha=0.2
            )

            # Create curve
            self.curves[metric] = plot.plot(
                pen=pg.mkPen(color, width=2),
                connect="finite"
            )

            self.body.addWidget(plot, 1)

        # --------------------------------------------------
        # 3. Real-time message log
        # --------------------------------------------------

        self.log = QPlainTextEdit()

        self.log.setReadOnly(True)

        self.log.document().setMaximumBlockCount(200)

        self.log.setMaximumHeight(110)

        self.body.addWidget(self.log)

    # ------------------------------------------------------
    # 4. Process incoming MQTT messages
    # ------------------------------------------------------

    def update_record(self, record):

        metric = record["metric"]

        raw_value = record["value"]

        # Convert pressure to hPa for display.
        # Temperature and humidity remain unchanged.

        if metric == "pressure":
            value = pressure_to_hpa(raw_value)
        else:
            value = raw_value

        # Update indicator card

        if value is None:
            shown_value = "缺失"
        else:
            shown_value = f"{value:g} {UNITS[metric]}"

        self.labels[metric].setText(
            NAMES[metric] + "  " + shown_value
        )

        # Convert observation time to Unix timestamp

        observed = datetime.fromisoformat(
            record["observed_at"]
        )

        timestamp = (
            observed - datetime(1970, 1, 1)
        ).total_seconds()

        # Prepare chart value

        if value is None:
            plotted = float("nan")
        else:
            plotted = float(value)

        # Save recent observations

        self.series[metric].append(
            (timestamp, plotted)
        )

        # Sort observations by timestamp

        points = sorted(
            self.series[metric]
        )

        x_values = [
            point[0] for point in points
        ]

        y_values = [
            point[1] for point in points
        ]

        # Update real-time curve

        self.curves[metric].setData(
            x_values,
            y_values
        )

        # Append message log

        self.log.appendPlainText(
            f'{record["observed_at"]} '
            f'{metric} {shown_value}'
        )


# ----------------------------------------------------------
# 5. Application entry point
# ----------------------------------------------------------

if __name__ == "__main__":
    run(Subscriber)