export async function api(path: string, options: RequestInit = {}) {
  const isFormData = options.body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      credentials: "same-origin",
      headers: {
        "X-Requested-With": "XMLHttpRequest",
        ...(!isFormData ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
    });
  } catch (error) {
    throw new Error("Cannot reach the CommuteCircle server. Check your connection and try again.", { cause: error });
  }
  const body = await response.json().catch(() => {
    if (response.ok) throw new Error("The server returned an unreadable response. Please try again.");
    return {};
  });
  if (!response.ok) {
    const detail = Array.isArray(body.detail)
      ? body.detail.map((item: { msg?: string }) => item.msg).filter(Boolean).join("; ")
      : body.detail;
    const message = typeof detail === "string"
      ? detail
      : response.status >= 500
        ? "The CommuteCircle API is unavailable. Start the backend with `npm run dev:api` and try again."
        : "We could not complete that request. Check the details and try again.";
    throw new Error(message);
  }
  return body;
}
