import { Link } from "react-router";
import { EmptyState } from "../components/ui/Alert";

export function NotFoundPage() {
  return (
    <EmptyState title="Faqja nuk u gjet">
      <Link to="/" className="text-primary underline-offset-2 hover:underline">
        Kthehu te paneli
      </Link>
    </EmptyState>
  );
}
