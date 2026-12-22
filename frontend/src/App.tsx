import "./App.css";
import { DocumentInputsSection } from "./components/input/documentinputssection";
import { AnalysisWorkspace } from "./components/results/analysisworkspace";

export function App() {
  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-6 p-6">
      <header className="flex flex-col gap-1 border-b pb-4">
        <h1 className="text-xl font-semibold">Đối chiếu văn bản hành chính</h1>
        <p className="text-sm text-slate-600">
          Kiểm tra sai lệch, không khớp và điểm mơ hồ giữa văn bản nguồn và văn bản đối chiếu.
        </p>
      </header>

      <DocumentInputsSection />
      <AnalysisWorkspace />
    </main>
  );
}

export default App;
