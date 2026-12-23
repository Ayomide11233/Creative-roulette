import { LinkButton } from "../components/ui";

export function EmptyState({
  title,
  body,
  action,
}: {
  title: string;
  body: string;
  action?: { href: string; label: string };
}) {
  return (
    <div className="border-2 border-dashed border-current/40 px-6 py-16 text-center">
      <h2 className="font-display text-3xl font-black">{title}</h2>
      <p className="mx-auto mt-3 max-w-[46ch] font-display leading-snug opacity-70">{body}</p>
      {action ? (
        <div className="mt-6 flex justify-center">
          <LinkButton href={action.href}>{action.label}</LinkButton>
        </div>
      ) : null}
    </div>
  );
}
