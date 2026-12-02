import { Experience } from "../../features/landing/experience";
import { FinalCta } from "../../features/landing/final-cta";
import { Hero } from "../../features/landing/hero";
import { HowItWorks } from "../../features/landing/how-it-works";
import { SiteFooter } from "../../features/landing/site-footer";
import { SiteHeader } from "../../features/landing/site-header";

export default function Page() {
  return (
    <div className="landing">
      <SiteHeader />
      <main id="main">
        <Hero />
        <Experience />
        <HowItWorks />
        <FinalCta />
      </main>
      <SiteFooter />
    </div>
  );
}
