import { ErrorState } from "../components/states/app-states";

export default function NotFound() {
  return (
    <ErrorState
      kind="missing"
      title="This page wandered off."
      description="Our little robot is still looking, but this address does not lead anywhere."
    />
  );
}
