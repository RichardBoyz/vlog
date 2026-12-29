import { createRoot } from "react-dom/client";

import { App } from "./app";
import { data } from "./data";
import "./index.css";

document.title = `預覽：${data.title}`;
createRoot(document.getElementById("root")!).render(<App />);
