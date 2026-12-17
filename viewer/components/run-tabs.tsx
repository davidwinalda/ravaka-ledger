"use client";

import { useEffect, useState } from "react";

import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components/ui/tabs";

const TAB_NOTE: Record<string, string> = {
  story: "Every step, in order. Cited lines are highlighted.",
  evidence: "Each closing claim and the exact line it points at.",
  memory: "",
  cost: "What the model read each turn, and how much came from cache.",
};

export function RunTabs({
  story,
  evidence,
  memory,
  cost,
  counts,
}: {
  story: React.ReactNode;
  evidence: React.ReactNode;
  memory: React.ReactNode;
  cost: React.ReactNode;
  counts: { story: number; evidence: number; memory: number };
}) {
  const [tab, setTab] = useState("story");

  useEffect(() => {
    const showStory = () => setTab("story");
    const onHash = () => {
      if (window.location.hash.startsWith("#receipt-")) setTab("story");
    };
    window.addEventListener("ledger:story", showStory);
    window.addEventListener("hashchange", onHash);
    onHash();
    return () => {
      window.removeEventListener("ledger:story", showStory);
      window.removeEventListener("hashchange", onHash);
    };
  }, []);

  return (
    <Tabs value={tab} onValueChange={setTab} className="mt-8">
      <TabsList
        variant="line"
        className="h-auto! w-full flex-wrap justify-start gap-x-4 gap-y-1 border-b border-border bg-transparent p-0 md:gap-x-6"
      >
        <TabsTrigger
          value="story"
          className="flex-none gap-2 px-0 pb-2 text-[10px] uppercase tracking-[0.14em] after:bottom-0! md:text-[11px]"
        >
          Story
          <span className="text-[10px] tabular text-muted-foreground">
            {counts.story}
          </span>
        </TabsTrigger>
        <TabsTrigger
          value="evidence"
          className="flex-none gap-2 px-0 pb-2 text-[10px] uppercase tracking-[0.14em] after:bottom-0! md:text-[11px]"
        >
          Evidence
          <span className="text-[10px] tabular text-muted-foreground">
            {counts.evidence}
          </span>
        </TabsTrigger>
        <TabsTrigger
          value="memory"
          className="flex-none gap-2 px-0 pb-2 text-[10px] uppercase tracking-[0.14em] after:bottom-0! md:text-[11px]"
        >
          Memory test
          <span className="text-[10px] tabular text-muted-foreground">
            {counts.memory}
          </span>
        </TabsTrigger>
        <TabsTrigger
          value="cost"
          className="flex-none px-0 pb-2 text-[10px] uppercase tracking-[0.14em] after:bottom-0! md:text-[11px]"
        >
          Cost
        </TabsTrigger>
      </TabsList>

      {TAB_NOTE[tab] && (
        <p className="mt-3 text-xs text-muted-foreground">{TAB_NOTE[tab]}</p>
      )}

      <TabsContent value="story" className="pt-3">
        {story}
      </TabsContent>
      <TabsContent value="evidence" className="pt-3">
        {evidence}
      </TabsContent>
      <TabsContent value="memory" className="pt-3">
        {memory}
      </TabsContent>
      <TabsContent value="cost" className="pt-3">
        {cost}
      </TabsContent>
    </Tabs>
  );
}
