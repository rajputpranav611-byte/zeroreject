export default function Home() {
  return (
    <main className="flex min-h-screen items-center justify-center px-6 py-16">
      <section className="flex w-full max-w-3xl flex-col items-center gap-8 text-center">
        <h1
          className="bg-clip-text text-6xl font-bold tracking-tight text-transparent sm:text-7xl"
          style={{ backgroundImage: "var(--gradient)" }}
        >
          ZeroReject
        </h1>
        <p className="max-w-xl text-lg text-muted-text sm:text-xl">
          A clear pre-check for every PM-KISAN application.
        </p>
        <div className="mt-4 flex flex-col gap-4 text-2xl sm:text-3xl">
          <p className="font-gujarati" lang="gu">
            દરેક અરજી, પહેલી વાર સાચી
          </p>
          <p className="font-hindi" lang="hi">
            हर आवेदन, पहली बार सही
          </p>
        </div>
      </section>
    </main>
  );
}
