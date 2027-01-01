"use client";

import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import { useEffect, useRef, useState } from "react";

import { dateTime, money, usd } from "@/lib/format";
import { useTheme } from "@/lib/session-store";
import type { AccountRole, CaseGraph, GraphEdge } from "@/lib/types";

// Roles share three colours: a cycle's start is its "source", its ring its "middle".
const ROLE_VAR: Record<AccountRole, string> = {
  source: "--role-source",
  start: "--role-source",
  middle: "--role-middle",
  ring: "--role-middle",
  target: "--role-target",
};

export const ROLE_NAME: Record<AccountRole, string> = {
  source: "Source",
  start: "Start of ring",
  middle: "Middle",
  ring: "In the ring",
  target: "Target",
};

const MAX_EDGE_LABELS = 24; // more than this and labels pile up: show them on hover instead

function css(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

// Where each account goes. Fans and scatter-gathers read left to right
// (source -> middle -> target). A cycle is drawn as a ring, in payment order.
function positions(graph: CaseGraph, width: number, height: number) {
  const pos: Record<string, { x: number; y: number }> = {};
  const isRing = graph.nodes.some((n) => n.role === "start" || n.role === "ring");
  const pad = 48;

  if (isRing) {
    const order: string[] = [];
    for (const e of graph.edges) {
      for (const a of [e.source, e.target]) if (!order.includes(a)) order.push(a);
    }
    for (const n of graph.nodes) if (!order.includes(n.id)) order.push(n.id);
    const r = Math.max(60, Math.min(width, height) / 2 - pad);
    order.forEach((id, i) => {
      const angle = -Math.PI / 2 + (2 * Math.PI * i) / order.length;
      pos[id] = { x: width / 2 + r * Math.cos(angle), y: height / 2 + r * Math.sin(angle) };
    });
    return pos;
  }

  const columns: Record<string, string[]> = { source: [], middle: [], target: [] };
  for (const n of graph.nodes) columns[n.role === "source" || n.role === "target" ? n.role : "middle"].push(n.id);
  const used = (["source", "middle", "target"] as const).filter((c) => columns[c].length);
  used.forEach((col, ci) => {
    const x = used.length === 1 ? width / 2 : pad + ((width - 2 * pad) * ci) / (used.length - 1);
    const ids = columns[col];
    const gap = Math.min(56, (height - 2 * pad) / Math.max(1, ids.length - 1));
    const top = height / 2 - (gap * (ids.length - 1)) / 2;
    ids.forEach((id, i) => (pos[id] = { x, y: ids.length === 1 ? height / 2 : top + gap * i }));
  });
  return pos;
}

interface Hover {
  x: number;
  y: number;
  lines: string[];
}

const TOOLTIP_WIDTH = 240;

export default function CaseGraphView({ graph }: { graph: CaseGraph }) {
  const box = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);
  const theme = useTheme();
  const [hover, setHover] = useState<Hover | null>(null);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const { width, height } = el.getBoundingClientRect();
    const pos = positions(graph, width, height);
    const showLabels = graph.edges.length <= MAX_EDGE_LABELS;
    const edgesById = new Map<string, GraphEdge>(graph.edges.map((e) => [String(e.tx_id), e]));

    const elements: ElementDefinition[] = [
      ...graph.nodes.map((n) => ({
        data: { id: n.id, label: n.id, role: n.role, bank: n.bank, color: css(ROLE_VAR[n.role]) },
        position: pos[n.id],
      })),
      ...graph.edges.map((e) => ({
        data: {
          id: String(e.tx_id),
          source: e.source,
          target: e.target,
          label: showLabels ? `${usd(e.amount_usd)} · ${dateTime(e.timestamp)}` : "",
        },
      })),
    ];

    const text = css("--text");
    const muted = css("--muted");
    const line = css("--line-strong");
    const bg = css("--panel");
    const accent = css("--accent");

    const instance = cytoscape({
      container: el,
      elements,
      layout: { name: "preset", fit: true, padding: 36 },
      minZoom: 0.2,
      maxZoom: 3,
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(color)",
            width: 16,
            height: 16,
            "border-width": 2,
            "border-color": bg,
            label: "data(label)",
            color: muted,
            "font-size": 9,
            "font-family": css("--font-geist-mono") || "monospace",
            "text-valign": "bottom",
            "text-margin-y": 4,
            "text-background-color": bg,
            "text-background-opacity": 0.85,
            "text-background-padding": "1px",
          },
        },
        { selector: "node[role = 'start']", style: { width: 22, height: 22, shape: "diamond" } },
        { selector: "node[role = 'target']", style: { shape: "round-rectangle" } },
        {
          selector: "edge",
          style: {
            width: 1.5,
            "line-color": line,
            "target-arrow-color": line,
            "target-arrow-shape": "triangle",
            "arrow-scale": 0.8,
            "curve-style": "bezier",
            label: "data(label)",
            color: muted,
            "font-size": 8,
            "text-rotation": "autorotate",
            "text-background-color": bg,
            "text-background-opacity": 0.9,
            "text-background-padding": "1px",
          },
        },
        { selector: ".faded", style: { opacity: 0.15 } },
        {
          selector: "edge.lit",
          style: { "line-color": accent, "target-arrow-color": accent, width: 2, color: text, "z-index": 10 },
        },
        { selector: "node.lit", style: { color: text, "z-index": 10 } },
      ],
    });

    function focus(ids: cytoscape.Collection) {
      instance.elements().addClass("faded").removeClass("lit");
      ids.removeClass("faded").addClass("lit");
    }
    function clear() {
      instance.elements().removeClass("faded lit");
      setHover(null);
    }

    // Keep the tooltip inside the box: flip it left near the right edge.
    const place = (p: { x: number; y: number }) => ({
      x: Math.max(4, Math.min(p.x + 12, el.clientWidth - TOOLTIP_WIDTH)),
      y: p.y + 12,
    });

    instance.on("mouseover", "node", (e) => {
      const n = e.target;
      focus(n.closedNeighborhood());
      const out = n.outgoers("edge").length;
      const inn = n.incomers("edge").length;
      setHover({
        ...place(e.renderedPosition),
        lines: [n.id(), `${ROLE_NAME[n.data("role") as AccountRole]} · bank ${n.data("bank")}`, `${inn} in, ${out} out in this case`],
      });
    });
    instance.on("mouseover", "edge", (e) => {
      const edge = edgesById.get(e.target.id());
      if (!edge) return;
      focus(e.target.union(e.target.connectedNodes()));
      setHover({
        ...place(e.renderedPosition),
        lines: [
          `${usd(edge.amount_usd)} (${money(edge.amount_paid, edge.payment_currency)})`,
          `${dateTime(edge.timestamp)} UTC`,
          `${edge.source} → ${edge.target}`,
        ],
      });
    });
    instance.on("mouseout", clear);
    instance.on("pan zoom", () => setHover(null));

    cy.current = instance;
    return () => {
      instance.destroy();
      cy.current = null;
    };
  }, [graph, theme]);

  return (
    <div className="relative h-full w-full">
      <div ref={box} className="h-full w-full" aria-label="Graph of the accounts and payments in this case" role="img" />
      {hover && (
        <div
          className="pointer-events-none absolute z-10 rounded-md border border-line-strong bg-panel-2 px-2.5 py-1.5 text-xs shadow-lg"
          style={{ left: hover.x, top: hover.y, width: TOOLTIP_WIDTH }}
        >
          {hover.lines.map((l, i) => (
            <div key={i} className={i === 0 ? "font-mono text-text" : "text-muted"}>
              {l}
            </div>
          ))}
        </div>
      )}
      <button
        onClick={() => cy.current?.fit(undefined, 36)}
        className="absolute right-2 top-2 rounded border border-line bg-panel-2 px-2 py-0.5 text-xs text-muted hover:text-text"
      >
        Fit
      </button>
    </div>
  );
}
