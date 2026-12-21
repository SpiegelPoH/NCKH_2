import { z } from "zod";

export const FindingStatusSchema = z.enum([
  "MATCH",
  "MISMATCH",
  "DEVIATION",
  "AMBIGUOUS",
]);

export const TextSpanSchema = z
  .object({
    start: z.number().int().nonnegative().default(0),
    end: z.number().int().nonnegative().default(0),
    text: z.string().default(""),
  })
  .refine((span) => span.end > span.start);

export const FindingSchema = z.object({
  id: z.string(),
  status: FindingStatusSchema.default("AMBIGUOUS"),
  node_id: z.string().nullable().default(null),
  summary: z.string().default(""),
  source_span: TextSpanSchema.nullable().default(null),
  reference_span: TextSpanSchema.nullable().default(null),
});

export const GraphNodeSchema = z.object({
  id: z.string(),
  label: z.string().default(""),
  status: FindingStatusSchema.default("MATCH"),
});

export const GraphEdgeSchema = z.object({
  source: z.string(),
  target: z.string(),
  relation: z.string().default("RELATES"),
});

export const AnalysisResultSchema = z.object({
  relatedness_score: z.number().min(0).max(1).default(0),
  layer_scores: z
    .object({
      predicate: z.number().default(0),
      tree: z.number().default(0),
      graph: z.number().default(0),
      proposition: z.number().default(0),
    })
    .default({
      predicate: 0,
      tree: 0,
      graph: 0,
      proposition: 0,
    }),
  findings: z.array(FindingSchema).default([]),
  graph: z
    .object({
      nodes: z.array(GraphNodeSchema).default([]),
      edges: z.array(GraphEdgeSchema).default([]),
    })
    .default({ nodes: [], edges: [] }),
});

export type AnalysisResult = z.infer<typeof AnalysisResultSchema>;
export type FindingStatus = z.infer<typeof FindingStatusSchema>;
