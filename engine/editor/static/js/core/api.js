// The editor server's JSON API. Every call carries the page's token.

const TOKEN = document.querySelector('meta[name="tz-token"]').content;

export async function api(method, route, body) {
  const options = { method, headers: { "X-TZ-Token": TOKEN } };
  let url = "/api/" + route;
  if (method === "GET" && body) url += "?" + new URLSearchParams(body);
  else if (body) {
    options.body = JSON.stringify(body);
    options.headers["Content-Type"] = "application/json";
  }
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("Can't reach the editor. Is its terminal window still open?");
  }
  const data = await response.json().catch(() => ({ error: "bad response from the editor" }));
  if (!response.ok) {
    const err = new Error(data.error || response.statusText);
    err.status = response.status;
    throw err;
  }
  return data;
}

export const get = (route, query) => api("GET", route, query);
export const post = (route, body) => api("POST", route, body);
