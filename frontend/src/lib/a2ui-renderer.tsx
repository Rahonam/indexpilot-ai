"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { AllocationChart, type AllocationChartProps } from "@/components/catalog/AllocationChart";
import { ApprovalBanner, type ApprovalBannerProps } from "@/components/catalog/ApprovalBanner";
import {
  ComplianceChecklist,
  type ComplianceChecklistProps,
} from "@/components/catalog/ComplianceChecklist";
import {
  DivisorAdjustmentCard,
  type DivisorAdjustmentCardProps,
} from "@/components/catalog/DivisorAdjustmentCard";
import { FallbackCard } from "@/components/catalog/FallbackCard";
import {
  MethodologySliderForm,
  type MethodologySliderFormProps,
} from "@/components/catalog/MethodologySliderForm";
import {
  RebalanceDiffTable,
  type RebalanceDiffTableProps,
} from "@/components/catalog/RebalanceDiffTable";
import { MetricCard, RiskMetricStrip } from "@/components/catalog/RiskMetricStrip";
import { StepProgress, type StepProgressProps } from "@/components/catalog/StepProgress";
import { resolvePointer } from "@/lib/json-patch";
import type {
  A2UIComponentNode,
  A2UISurfaceState,
  ActionDispatchFn,
  MetricItem,
} from "@/lib/protocol-types";

function isPathBinding(value: unknown): value is { "@path": string } {
  return (
    typeof value === "object" &&
    value !== null &&
    "@path" in value &&
    typeof (value as Record<string, unknown>)["@path"] === "string"
  );
}

/** Resolve A2UI v1.0 `@path` bindings against the surface's dataModel. */
function resolveProps(
  props: Record<string, unknown> | undefined,
  dataModel: Record<string, unknown>
): Record<string, unknown> {
  if (!props) return {};
  const resolved: Record<string, unknown> = {};
  for (const [key, val] of Object.entries(props)) {
    resolved[key] = isPathBinding(val) ? resolvePointer(dataModel, val["@path"]) : val;
  }
  return resolved;
}

/** Collect bound `@path` strings for the optional developer showcase overlay. */
function extractBoundPaths(props: Record<string, unknown> | undefined): string[] {
  if (!props) return [];
  const paths: string[] = [];
  for (const val of Object.values(props)) {
    if (isPathBinding(val)) {
      paths.push(val["@path"]);
    }
  }
  return paths;
}

function SurfaceNodeWrapper({
  componentType,
  boundPaths,
  dataSignature,
  highlightMode,
  children,
}: {
  componentType: string;
  boundPaths: string[];
  dataSignature: string;
  highlightMode: boolean;
  children: React.ReactNode;
}) {
  const prevSigRef = useRef<string | null>(null);
  const [pulsing, setPulsing] = useState(false);

  useEffect(() => {
    if (prevSigRef.current === null) {
      prevSigRef.current = dataSignature;
      return;
    }
    if (prevSigRef.current !== dataSignature) {
      prevSigRef.current = dataSignature;
      setPulsing(true);
      const timer = window.setTimeout(() => setPulsing(false), 780);
      return () => window.clearTimeout(timer);
    }
  }, [dataSignature]);

  const badgeLabel =
    boundPaths.length > 0
      ? `${componentType} · ${boundPaths.slice(0, 2).join(", ")}${
          boundPaths.length > 2 ? ` +${boundPaths.length - 2}` : ""
        }`
      : componentType;

  return (
    <div
      data-a2ui-component={componentType}
      className={[
        "relative rounded-xl a2ui-node-enter",
        pulsing ? "a2ui-node-pulse" : "",
        highlightMode
          ? "outline outline-1 outline-dashed outline-sky-500/75 outline-offset-[3px]"
          : "",
      ]
        .filter(Boolean)
        .join(" ")}
    >
      {highlightMode ? (
        <span
          aria-hidden="true"
          className="pointer-events-none absolute -top-2.5 right-3 z-10 rounded-full border border-sky-300 bg-sky-50 px-2 py-0.5 font-mono text-[10px] font-medium text-sky-800 shadow-sm"
        >
          {badgeLabel}
        </span>
      ) : null}
      {children}
    </div>
  );
}

interface RenderContext {
  onAction?: ActionDispatchFn;
  busy: boolean;
}

type CatalogRendererFn = (
  node: A2UIComponentNode,
  resolvedProps: Record<string, unknown>,
  renderChildren: (ids?: string[]) => React.ReactNode,
  ctx: RenderContext
) => React.ReactNode;

/**
 * Strictly governed component allowlist mapped to local shadcn/ui components.
 * Zero eval() and zero arbitrary LLM-generated JSX execution.
 */
const COMPONENT_REGISTRY: Record<string, CatalogRendererFn> = {
  SurfaceGrid: (node, props, renderChildren) => {
    const columns = Number(props.columns ?? 1);
    const gridClass =
      columns === 2
        ? "grid gap-5 lg:grid-cols-2"
        : columns === 3
          ? "grid gap-5 md:grid-cols-3"
          : "flex flex-col gap-5";
    return <div className={gridClass}>{renderChildren(node.children)}</div>;
  },
  StepProgress: (_node, props) => (
    <StepProgress {...(props as unknown as StepProgressProps)} />
  ),
  RiskMetricStrip: (_node, props) => (
    <RiskMetricStrip metrics={(props.metrics as MetricItem[]) ?? []} />
  ),
  MetricCard: (_node, props) => (
    <MetricCard {...(props as unknown as MetricItem)} />
  ),
  ComplianceChecklist: (_node, props, _rc, ctx) => (
    <ComplianceChecklist
      {...(props as unknown as ComplianceChecklistProps)}
      onAction={ctx.onAction}
      busy={ctx.busy}
    />
  ),
  AllocationChart: (_node, props) => (
    <AllocationChart {...(props as unknown as AllocationChartProps)} />
  ),
  MethodologySliderForm: (_node, props, _rc, ctx) => (
    <MethodologySliderForm
      {...(props as unknown as MethodologySliderFormProps)}
      onAction={ctx.onAction}
      busy={ctx.busy}
    />
  ),
  RebalanceDiffTable: (_node, props) => (
    <RebalanceDiffTable {...(props as unknown as RebalanceDiffTableProps)} />
  ),
  DivisorAdjustmentCard: (_node, props, _rc, ctx) => (
    <DivisorAdjustmentCard
      {...(props as unknown as DivisorAdjustmentCardProps)}
      onAction={ctx.onAction}
      busy={ctx.busy}
    />
  ),
  ApprovalBanner: (_node, props, _rc, ctx) => (
    <ApprovalBanner
      {...(props as unknown as ApprovalBannerProps)}
      onAction={ctx.onAction}
      busy={ctx.busy}
    />
  ),
};

export interface A2UISurfaceProps {
  surface: A2UISurfaceState;
  onAction?: ActionDispatchFn;
  busy?: boolean;
}

export function A2UISurface({
  surface,
  onAction,
  busy = false,
}: A2UISurfaceProps) {
  const [highlightMode, setHighlightMode] = useState(false);

  // Hidden developer/demo showcase overlay: enable via `?highlight=ui` or Ctrl/Cmd + Shift + .
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const flag = params.get("highlight");
    if (flag === "ui" || flag === "1" || flag === "true") {
      setHighlightMode(true);
    }

    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.shiftKey && event.key === ".") {
        event.preventDefault();
        setHighlightMode((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const ctx: RenderContext = useMemo(() => ({ onAction, busy }), [onAction, busy]);

  const renderNode = (nodeId: string, visited: Set<string>): React.ReactNode => {
    if (visited.has(nodeId)) {
      return (
        <FallbackCard
          key={nodeId}
          nodeId={nodeId}
          message={`Detected a circular layout reference at '${nodeId}'.`}
        />
      );
    }

    const node = surface.components[nodeId];
    if (!node) {
      return (
        <FallbackCard
          key={nodeId}
          nodeId={nodeId}
          message={`Section '${nodeId}' is still loading or unavailable.`}
        />
      );
    }

    const renderer = COMPONENT_REGISTRY[node.component];
    if (!renderer) {
      return <FallbackCard key={node.id} nodeId={node.id} />;
    }

    const nextVisited = new Set(visited);
    nextVisited.add(nodeId);

    const resolvedProps = resolveProps(node.props, surface.dataModel);
    const renderChildren = (childIds?: string[]) =>
      (childIds ?? []).map((cid) => renderNode(cid, nextVisited));

    const content = renderer(node, resolvedProps, renderChildren, ctx);

    // Keep layout containers unwrapped so only dynamic catalog cards animate/outline
    if (node.component === "SurfaceGrid") {
      return <React.Fragment key={node.id}>{content}</React.Fragment>;
    }

    let dataSignature = "";
    try {
      dataSignature = JSON.stringify(resolvedProps);
    } catch {
      dataSignature = String(Date.now());
    }

    return (
      <SurfaceNodeWrapper
        key={node.id}
        componentType={node.component}
        boundPaths={extractBoundPaths(node.props)}
        dataSignature={dataSignature}
        highlightMode={highlightMode}
      >
        {content}
      </SurfaceNodeWrapper>
    );
  };

  return (
    <div
      data-a2ui-surface={surface.surfaceId}
      data-a2ui-catalog={surface.catalogId}
      data-a2ui-highlight={highlightMode ? "on" : "off"}
      className="w-full"
    >
      {renderNode(surface.rootComponentId, new Set())}
    </div>
  );
}
