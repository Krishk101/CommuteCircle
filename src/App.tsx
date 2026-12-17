import { useState } from "react";

function App() {
  const [activePage, setActivePage] = useState("home");

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Navigation */}
      <header className="bg-white border-b border-slate-200">
        <nav className="max-w-7xl mx-auto px-6 py-5 flex flex-wrap justify-between items-center gap-4">
          <div className="text-2xl font-bold text-slate-900">
            Commute<span className="text-emerald-600">Circle</span>
          </div>

          <div className="flex flex-wrap gap-5 text-sm font-medium">
            <button
              onClick={() => setActivePage("home")}
              className="hover:text-emerald-600"
            >
              Home
            </button>

            <button
              onClick={() => setActivePage("find")}
              className="hover:text-emerald-600"
            >
              Find Ride
            </button>

            <button
              onClick={() => setActivePage("offer")}
              className="hover:text-emerald-600"
            >
              Offer Ride
            </button>
          </div>
        </nav>
      </header>

      {activePage === "home" ? (
        <main>
          {/* Hero Section */}
          <section className="bg-slate-900 text-white">
            <div className="max-w-7xl mx-auto px-6 py-20 grid md:grid-cols-2 gap-12 items-center">
              <div>
                <p className="text-emerald-400 font-semibold mb-4">
                  THE SMARTER WAY TO COMMUTE
                </p>

                <h1 className="text-4xl md:text-6xl font-bold leading-tight">
                  Your Route.
                  <br />
                  Your People.
                  <br />
                  <span className="text-emerald-400">
                    Your Circle.
                  </span>
                </h1>

                <p className="text-slate-300 mt-6 text-lg leading-relaxed">
                  Connect with office commuters traveling your way.
                  Share rides, reduce commuting costs, and make
                  everyday travel easier.
                </p>

                <div className="flex flex-wrap gap-4 mt-8">
                  <button
                    onClick={() => setActivePage("find")}
                    className="bg-emerald-500 hover:bg-emerald-400 text-slate-950 px-7 py-3 rounded-xl font-semibold"
                  >
                    Find a Ride
                  </button>

                  <button
                    onClick={() => setActivePage("offer")}
                    className="border border-white px-7 py-3 rounded-xl font-semibold hover:bg-white hover:text-slate-900"
                  >
                    Offer a Ride
                  </button>
                </div>
              </div>

              {/* Hero Image */}
              <div className="relative">
                <img
                  src="/images/office-commute.png"
                  alt="Office commuters sharing a journey"
                  className="rounded-2xl shadow-2xl w-full h-96 object-cover"
                />
              </div>
            </div>
          </section>

          {/* Features */}
          <section className="max-w-7xl mx-auto px-6 py-20">
            <div className="text-center mb-12">
              <h2 className="text-3xl font-bold text-slate-900">
                Why CommuteCircle?
              </h2>
              <p className="text-slate-600 mt-3">
                Make your daily office commute simpler.
              </p>
            </div>

            <div className="grid md:grid-cols-3 gap-6">
              {[
                {
                  title: "Verified Community",
                  description:
                    "Connect with commuters whose workplace affiliation has been checked.",
                },
                {
                  title: "Smart Ride Matching",
                  description:
                    "Discover rides based on location, destination, and timing.",
                },
                {
                  title: "Save on Commuting",
                  description:
                    "Share eligible travel expenses and reduce unnecessary solo trips.",
                },
              ].map((feature) => (
                <div
                  key={feature.title}
                  className="bg-white p-8 rounded-2xl shadow-sm border border-slate-200"
                >
                  <h3 className="text-xl font-semibold text-slate-900">
                    {feature.title}
                  </h3>
                  <p className="text-slate-600 mt-3">
                    {feature.description}
                  </p>
                </div>
              ))}
            </div>
          </section>
        </main>
      ) : (
        <main className="max-w-7xl mx-auto px-6 py-20">
          <h1 className="text-3xl font-bold text-slate-900">
            {activePage === "find" ? "Find a Ride" : "Offer a Ride"}
          </h1>
          <p className="mt-4 text-slate-600">
            This feature is under development.
          </p>
          <button
            onClick={() => setActivePage("home")}
            className="mt-6 text-emerald-700 font-semibold"
          >
            Back to Home
          </button>
        </main>
      )}

      <footer className="bg-slate-950 text-slate-400 text-center py-6">
        © 2026 CommuteCircle. Same Route. Shared Ride. Smarter Commute.
      </footer>
    </div>
  );
}

export default App;