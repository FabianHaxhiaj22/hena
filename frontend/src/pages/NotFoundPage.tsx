import { Link } from "react-router";
import { EmptyState } from "../components/ui/Alert";

export function NotFoundPage() {
  return (
    <EmptyState title="Faqja nuk u gjet">
      <Link to="/" className="link font-sans font-semibold text-text">
        Kthehu te kreu
      </Link>
    </EmptyState>
  );
}
