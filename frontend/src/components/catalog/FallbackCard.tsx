"use client";

import { ShieldBan } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";

export function FallbackCard({
  nodeId,
  message,
}: {
  componentType?: string;
  nodeId: string;
  message?: string;
}) {
  return (
    <Card className="border-amber-300 bg-amber-50/60">
      <CardContent className="flex items-start gap-3 p-4 text-xs text-amber-900">
        <ShieldBan className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
        <div>
          <p className="font-semibold">Section unavailable</p>
          <p className="mt-0.5 text-amber-800">
            {message ??
              `This view ('${nodeId}') could not be rendered because it is not an approved display block.`}
          </p>
        </div>
      </CardContent>
    </Card>
  );
}
