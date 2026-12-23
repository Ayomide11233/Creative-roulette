import { LinkButton } from "../components/ui";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-[700px] flex-col justify-center px-4 md:px-8">
      <h1 className="font-display text-mega font-black uppercase">404</h1>
      <p className="mt-4 font-display text-2xl leading-snug">
        Nothing at this address. The machine only builds what you spin.
      </p>
      <div className="mt-8">
        <LinkButton href="/spin">Spin the roulette</LinkButton>
      </div>
    </main>
  );
}
