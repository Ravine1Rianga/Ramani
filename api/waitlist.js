const SUPABASE_URL = process.env.SUPABASE_URL;
const SUPABASE_SERVICE_ROLE_KEY = process.env.SUPABASE_SERVICE_ROLE_KEY;

function sendJson(res, status, payload) {
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.end(JSON.stringify(payload));
}

async function readJsonBody(req) {
  if (req.body && typeof req.body === "object") return req.body;
  if (typeof req.body === "string") return JSON.parse(req.body);

  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const raw = Buffer.concat(chunks).toString("utf-8");
  return raw ? JSON.parse(raw) : {};
}

async function supabaseRequest(path, options = {}) {
  if (!SUPABASE_URL || !SUPABASE_SERVICE_ROLE_KEY) {
    throw new Error("Missing Supabase environment variables.");
  }

  const response = await fetch(`${SUPABASE_URL}/rest/v1/${path}`, {
    ...options,
    headers: {
      apikey: SUPABASE_SERVICE_ROLE_KEY,
      Authorization: `Bearer ${SUPABASE_SERVICE_ROLE_KEY}`,
      "Content-Type": "application/json",
      Prefer: "return=representation",
      ...(options.headers || {}),
    },
  });

  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }

  if (!response.ok) {
    const message = data?.message || data?.error || "Database request failed.";
    const err = new Error(message);
    err.status = response.status;
    throw err;
  }

  return data;
}

module.exports = async (req, res) => {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET,POST,OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");

  if (req.method === "OPTIONS") {
    res.statusCode = 204;
    return res.end();
  }

  try {
    if (req.method === "POST") {
      const body = await readJsonBody(req);
      const firstName = (body.firstName || "").trim();
      const email = (body.email || "").trim().toLowerCase();
      const source = (body.source || "website").trim();

      if (!firstName || !email) {
        return sendJson(res, 400, { error: "First name and email are required." });
      }
      if (!email.includes("@") || !email.includes(".")) {
        return sendJson(res, 400, { error: "Please enter a valid email address." });
      }

      const createdAt = new Date().toISOString();

      try {
        const inserted = await supabaseRequest("waitlist", {
          method: "POST",
          body: JSON.stringify([
            {
              first_name: firstName,
              email,
              source,
              created_at: createdAt,
            },
          ]),
        });

        return sendJson(res, 201, {
          message: "Successfully added to waitlist.",
          row: inserted?.[0] || null,
        });
      } catch (error) {
        // Supabase/Postgres unique violation
        if (error.status === 409 || String(error.message).toLowerCase().includes("duplicate")) {
          return sendJson(res, 409, { error: "This email is already on the waitlist." });
        }
        throw error;
      }
    }

    if (req.method === "GET") {
      const rows = await supabaseRequest(
        "waitlist?select=id,first_name,email,source,created_at&order=id.desc"
      );
      return sendJson(res, 200, rows || []);
    }

    return sendJson(res, 405, { error: "Method not allowed." });
  } catch (error) {
    return sendJson(res, error.status || 500, {
      error: error.message || "Internal server error.",
    });
  }
};
