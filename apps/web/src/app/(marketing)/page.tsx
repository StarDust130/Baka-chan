import { Hero } from "../../features/landing/hero";
import { SiteHeader } from "../../features/landing/site-header";
import { SiteFooter } from "../../features/landing/site-footer";
import { MarketingSections } from "../../features/landing/marketing-sections";
import "../../features/landing/marketing.css";

export default function Page() {
  return (
    <div className="landing baka-marketing">
      <SiteHeader />
      <main id="main">
        <Hero />
        <MarketingSections />
      </main>
      <SiteFooter />
    </div>
  );
}
