import { afterEach, describe, expect, it, vi } from "vitest";

import { getApiBaseUrl } from "@/lib/api/apiBaseUrl";

describe("getApiBaseUrl", () => {
  const originalEnv = process.env.NEXT_PUBLIC_API_BASE_URL;

  afterEach(() => {
    process.env.NEXT_PUBLIC_API_BASE_URL = originalEnv;
    vi.unstubAllGlobals();
  });

  it("usa NEXT_PUBLIC_API_BASE_URL quando definida", () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://backend:8000";

    expect(getApiBaseUrl()).toBe("http://backend:8000");
  });

  it("remove barra(s) final(is) de NEXT_PUBLIC_API_BASE_URL para não duplicar no path", () => {
    // Achado no code-review (2026-09-24): "http://backend:8000/" + "/api/..."
    // vira "http://backend:8000//api/..." (barra dupla) nas chamadoras, que
    // o roteador do FastAPI não trata como a rota real — 404 silencioso.
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://backend:8000/";

    expect(getApiBaseUrl()).toBe("http://backend:8000");
  });

  it("em http, deriva do hostname da própria página com a porta 8000", () => {
    delete process.env.NEXT_PUBLIC_API_BASE_URL;
    vi.stubGlobal("location", {
      protocol: "http:",
      hostname: "augustoglauco.duckdns.org",
      origin: "http://augustoglauco.duckdns.org:3001",
    });

    expect(getApiBaseUrl()).toBe("http://augustoglauco.duckdns.org:8000");
  });

  it("em https, usa a própria origem da página (o Caddy da 3443 repassa /api ao backend)", () => {
    // Sem isso, a página https chamaria https://...:8000, que não fala TLS
    // (e http://...:8000 seria bloqueado como mixed content).
    delete process.env.NEXT_PUBLIC_API_BASE_URL;
    vi.stubGlobal("location", {
      protocol: "https:",
      hostname: "augustoglauco.duckdns.org",
      origin: "https://augustoglauco.duckdns.org:3443",
    });

    expect(getApiBaseUrl()).toBe("https://augustoglauco.duckdns.org:3443");
  });
});
