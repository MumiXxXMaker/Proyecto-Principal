package com.calcewardrobe.app;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

final class NativeApi {
    private static final String API_BASE = "https://calcewardrobe1.onrender.com";
    private static final int CONNECT_TIMEOUT_MS = 15000;
    private static final int READ_TIMEOUT_MS = 120000;

    private NativeApi() {}

    static JSONObject loadConfig() throws IOException, JSONException {
        return request("GET", API_BASE + "/api/mobile/v1/config", null, null, null);
    }

    static JSONObject signIn(JSONObject config, String email, String password)
            throws IOException, JSONException {
        String supabaseUrl = config.getString("supabase_url");
        String key = config.getString("supabase_publishable_key");
        return request(
                "POST",
                supabaseUrl + "/auth/v1/token?grant_type=password",
                key,
                null,
                new JSONObject()
                        .put("email", email)
                        .put("password", password)
        );
    }

    static JSONObject signUp(JSONObject config, String email, String password)
            throws IOException, JSONException {
        String supabaseUrl = config.getString("supabase_url");
        String key = config.getString("supabase_publishable_key");
        return request(
                "POST",
                supabaseUrl + "/auth/v1/signup",
                key,
                null,
                new JSONObject()
                        .put("email", email)
                        .put("password", password)
        );
    }

    static JSONObject requestTryOn(
            JSONObject config,
            String accessToken,
            String personImageBase64,
            String productUrl
    ) throws IOException, JSONException {
        String key = config.getString("supabase_publishable_key");
        JSONObject body = new JSONObject()
                .put("person_image_base64", personImageBase64)
                .put("product_urls", new org.json.JSONArray().put(productUrl))
                .put("provider", "automatic")
                .put("gender", "woman");
        return request(
                "POST",
                API_BASE + "/api/try-on",
                key,
                accessToken,
                body
        );
    }

    private static JSONObject request(
            String method,
            String url,
            String apiKey,
            String accessToken,
            JSONObject body
    ) throws IOException, JSONException {
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
            try {
                connection.setRequestMethod(method);
                connection.setConnectTimeout(CONNECT_TIMEOUT_MS);
                connection.setReadTimeout(READ_TIMEOUT_MS);
                connection.setRequestProperty("Accept", "application/json");
                if (apiKey != null && !apiKey.isEmpty()) {
                    connection.setRequestProperty("apikey", apiKey);
            }
                if (accessToken != null && !accessToken.isEmpty()) {
                    connection.setRequestProperty("Authorization", "Bearer " + accessToken);
                }
                if (body != null) {
                    connection.setDoOutput(true);
                    connection.setRequestProperty(
                            "Content-Type",
                            "application/json; charset=utf-8"
                    );
                    try (OutputStream output = connection.getOutputStream()) {
                        output.write(body.toString().getBytes(StandardCharsets.UTF_8));
                    }
                }

                int status = connection.getResponseCode();
                InputStream responseStream = status >= 200 && status < 300
                        ? connection.getInputStream()
                        : connection.getErrorStream();
                String responseText = responseStream == null ? "" : readText(responseStream);
                JSONObject result;
                try {
                    result = responseText.isEmpty() ? new JSONObject() : new JSONObject(responseText);
                } catch (JSONException exception) {
                    if (status < 200 || status >= 300) {
                        throw new IOException(
                                "El servicio respondió HTTP " + status + ".",
                                exception
                        );
                    }
                    throw exception;
                }
            if (status < 200 || status >= 300) {
                    String message = result.optString(
                            "msg",
                            result.optString(
                                    "message",
                                    result.optString("error_description", result.optString("error"))
                            )
                    );
                    throw new IOException(message.isEmpty()
                            ? "El servicio respondió HTTP " + status + "."
                            : message);
            }
                return result;
            } finally {
                connection.disconnect();
        }
    }

    private static String readText(InputStream input) throws IOException {
        try (InputStream stream = input; ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int count;
            while ((count = stream.read(buffer)) != -1) {
                output.write(buffer, 0, count);
            }
            return output.toString(StandardCharsets.UTF_8.name());
        }
    }
}
