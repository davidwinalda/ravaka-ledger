import { Landing } from "@/components/landing";
import { Footer, Masthead } from "@/components/masthead";
import { listRuns } from "@/lib/runs";

export const dynamic = "force-dynamic";

export default function Home() {
  const runs = listRuns();
  return (
    <>
      <Masthead />
      <Landing runs={runs} />
      <Footer />
    </>
  );
}
