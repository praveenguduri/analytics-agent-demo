import { useEffect, useRef, useState } from "react";

interface ChartProps {
  chart: Record<string, unknown>;
}

export function Chart({ chart }: ChartProps) {
  const container = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string>();

  useEffect(() => {
    let view: { finalize(): void } | undefined;
    let cancelled = false;
    const specification =
      "specification" in chart
        ? (chart.specification as Record<string, unknown>)
        : chart;
    if (!container.current) return;
    const target = container.current;
    import("vega-embed")
      .then(({ default: embed }) => embed(target, specification, {
        actions: false,
        renderer: "svg",
        config: {
          background: "transparent",
          axis: {
            labelColor: "#52606d",
            titleColor: "#273444",
            domainColor: "#cbd5df",
            gridColor: "#e8edf2",
            labelFont: "Inter, ui-sans-serif, system-ui",
            titleFont: "Inter, ui-sans-serif, system-ui",
          },
          title: {
            color: "#17212b",
            font: "Inter, ui-sans-serif, system-ui",
            fontSize: 14,
            anchor: "start",
          },
          view: { stroke: null },
          bar: { color: "#087f8c", cornerRadiusEnd: 3 },
          line: { color: "#087f8c", strokeWidth: 2.5 },
        },
      }))
      .then((result) => {
        if (cancelled) {
          result.view.finalize();
          return;
        }
        view = result.view;
        setError(undefined);
      })
      .catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "Chart unavailable");
      });
    return () => {
      cancelled = true;
      view?.finalize();
    };
  }, [chart]);

  if (error) {
    return <div className="chart-error">{error}</div>;
  }
  return <div className="chart" ref={container} aria-label="Analysis chart" />;
}
