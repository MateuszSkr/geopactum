import React from "react";

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, errorMessage: "" };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || "Nieoczekiwany błąd interfejsu",
    };
  }

  componentDidCatch(error, errorInfo) {
    console.error("Unhandled React ErrorBoundary error:", error, errorInfo);
    if (typeof window !== "undefined" && window.Sentry?.captureException) {
      window.Sentry.captureException(error, { extra: errorInfo });
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-[#06080a] text-slate-300 font-mono flex items-center justify-center p-6">
          <div className="max-w-lg w-full border-2 border-rose-600 bg-[#0a0d14] p-8 text-center shadow-[0_0_40px_rgba(225,29,72,0.25)]">
            <div className="text-xs font-bold tracking-widest text-rose-400 uppercase mb-2">
              [ BŁĄD KRYTYCZNY INTERFEJSU ]
            </div>
            <h1 className="text-xl font-black text-white uppercase tracking-widest mb-4">
              System napotkał nieoczekiwany wyjątek
            </h1>
            <p className="text-xs text-slate-400 bg-slate-950/70 border border-slate-800 p-3 mb-6 break-words">
              {this.state.errorMessage}
            </p>
            <div className="flex gap-3 justify-center">
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="px-5 py-2.5 bg-amber-500 hover:bg-amber-400 text-black font-bold text-xs uppercase tracking-widest transition-colors"
              >
                Odśwież stronę
              </button>
              <button
                type="button"
                onClick={() => {
                  window.location.href = "/";
                }}
                className="px-5 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold text-xs uppercase tracking-widest border border-slate-700 transition-colors"
              >
                Menu główne
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}

export default ErrorBoundary;

