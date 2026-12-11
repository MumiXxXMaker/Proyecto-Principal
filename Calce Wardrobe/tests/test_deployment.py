import base64
from io import BytesIO
import gzip
import json
import tempfile
import threading
import unittest
from email.message import Message
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from unittest.mock import patch

from PIL import Image

from web.servidor import (
    CATALOG_IMAGES_BY_URL,
    CATALOG_PRODUCTS,
    MedidasRequestHandler,
    _upper_body_reference_image,
    _virtual_try_on_category,
    _virtual_try_on_panel,
    _datatobiz_response_source,
    _datatobiz_try_on_with_fallback,
    _canonicalize_private_image,
    _cached_gzip_static_asset,
    _private_image_path_belongs_to_user,
    _scan_private_image_with_clamav,
    _supports_datatobiz_fallback,
    _try_on_with_fallback,
    _try_on_vton4,
    _try_on_clothing_api,
    renderizar_pagina,
)


class _FakeResponse:
    def __init__(self, body, headers=None):
        self.body = body
        self.headers = headers or {}

    def read(self, limit=-1):
        return self.body if limit < 0 else self.body[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _FakeImageRequestHandler:
    def __init__(self, image_bytes, path, upsert="false"):
        from email.message import Message

        self.headers = Message()
        self.headers["Authorization"] = "Bearer valid-user-token"
        self.headers["X-Storage-Path"] = path
        self.headers["X-Storage-Upsert"] = upsert
        self.headers["Content-Length"] = str(len(image_bytes))
        self.rfile = BytesIO(image_bytes)
        self.responses = []

    def _send_json(self, payload, status=200):
        self.responses.append((payload, status))

    def log_error(self, *_):
        pass


class _FakeContentRequestHandler:
    def __init__(self, accept_encoding):
        self.headers = Message()
        self.headers["Accept-Encoding"] = accept_encoding
        self.response_headers = {}
        self.response_status = None
        self.wfile = BytesIO()

    def send_response(self, status):
        self.response_status = status

    def send_header(self, name, value):
        self.response_headers[name] = value

    def end_headers(self):
        pass

    def send_error(self, status, message):
        self.response_status = status
        self.error_message = message

    def _send_content(self, *args, **kwargs):
        MedidasRequestHandler._send_content(self, *args, **kwargs)

    def _send_static_file(self, *args, **kwargs):
        MedidasRequestHandler._send_static_file(self, *args, **kwargs)


def _jpeg_fixture(width=300, height=300):
    output = BytesIO()
    Image.new("RGB", (width, height), "white").save(output, format="JPEG")
    return output.getvalue()


class DeploymentTests(unittest.TestCase):
    def test_application_requests_do_not_have_automatic_deadlines(self):
        project_root = Path(__file__).resolve().parents[1]
        app_script = (project_root / "web" / "app.js").read_text(
            encoding="utf-8"
        )
        server_script = (project_root / "web" / "servidor.py").read_text(
            encoding="utf-8"
        )
        profile_save = app_script.split(
            "const saveProfileImmediately = () =>",
            1,
        )[1].split("const uploadProfilePhoto =", 1)[0]

        self.assertNotIn("timeout=", server_script)
        self.assertNotIn("RAPIDAPI_TASK_TIMEOUT_SECONDS", server_script)
        self.assertNotIn("600000", app_script)
        self.assertNotIn("setTimeout", profile_save)
        self.assertIn(
            'field.addEventListener("change", saveProfileImmediately)',
            app_script,
        )
        self.assertIn("time.sleep(poll_interval)", server_script)

    def test_versioned_frontend_assets_use_immutable_cache_headers(self):
        for asset in ("styles.css", "app.js", "connectivity.js"):
            with self.subTest(asset=asset):
                response = _FakeContentRequestHandler("gzip")
                response.path = f"/{asset}?v=test"

                MedidasRequestHandler.do_GET(response)

                self.assertEqual(response.response_status, 200)
                self.assertEqual(
                    response.response_headers["Cache-Control"],
                    "public, max-age=31536000, immutable",
                )
                self.assertEqual(
                    response.response_headers["Content-Encoding"],
                    "gzip",
                )

    def test_android_download_links_to_standalone_github_release(self):
        page = renderizar_pagina({})
        release_url = (
            "https://github.com/MumiXxXMaker/Proyecto-Principal/releases/latest/"
            "download/CalceWardrobe.apk"
        )

        self.assertEqual(page.count(release_url), 2)
        self.assertNotIn("/downloads/CalceWardrobe.apk", page)

    def test_android_app_is_native_and_bundles_its_catalog_data(self):
        repository = Path(__file__).resolve().parents[2]
        android_source = repository / "android" / "app" / "src" / "main"
        manifest = (android_source / "AndroidManifest.xml").read_text(
            encoding="utf-8"
        )
        main_activity = (
            android_source / "java" / "com" / "calcewardrobe" / "app"
            / "MainActivity.java"
        ).read_text(encoding="utf-8")
        native_api = (
            android_source / "java" / "com" / "calcewardrobe" / "app"
            / "NativeApi.java"
        ).read_text(encoding="utf-8")
        assets = android_source / "assets"
        womenswear = json.loads(
            gzip.decompress(
                (assets / "catalog_womenswear.json.gz").read_bytes()
            ).decode("utf-8")
        )
        size_ranges = json.loads(
            (assets / "standard_sizes.json").read_text(encoding="utf-8")
        )

        self.assertTrue((assets / "fonts" / "montserrat-variable.ttf").is_file())
        self.assertTrue((assets / "fonts" / "OFL-Montserrat.txt").is_file())
        self.assertTrue((assets / "images" / "calce-isotipo.png").is_file())
        self.assertIn("fonts/montserrat-variable.ttf", main_activity)
        self.assertIn("Tu estilo, tu calce, tu manera de elegir.", main_activity)
        self.assertIn(
            '"Home", "Catálogo", "Tu Calce", "Probador", "Cuenta", "Info"',
            main_activity,
        )
        self.assertNotIn("WebView", main_activity)
        self.assertNotIn("android.webkit", main_activity)
        self.assertNotIn("android:autoVerify", manifest)
        self.assertNotIn("calcewardrobe1.onrender.com/?", main_activity)
        self.assertIn("android.permission.ACCESS_NETWORK_STATE", manifest)
        self.assertIn("registerDefaultNetworkCallback", main_activity)
        self.assertIn("NET_CAPABILITY_VALIDATED", main_activity)
        self.assertIn(
            "No hay conexión a internet. Conéctate a internet para continuar.",
            main_activity,
        )
        self.assertIn("/api/mobile/v1/config", native_api)
        self.assertGreater(len(womenswear["products"]), 10000)
        self.assertGreater(len(size_ranges), 0)

    def test_android_release_workflow_does_not_publish_apk_with_website(self):
        repository = Path(__file__).resolve().parents[2]
        workflow = (
            repository / ".github" / "workflows" / "build-android-apk.yml"
        ).read_text(encoding="utf-8")

        self.assertIn("releases", workflow)
        self.assertIn("paths:", workflow)
        self.assertIn("- android/**", workflow)
        self.assertIn("gh release create", workflow)
        self.assertIn("RUNNER_TEMP/CalceWardrobe.apk", workflow)
        self.assertNotIn("Calce Wardrobe/web/downloads", workflow)
        self.assertFalse(
            (repository / "Calce Wardrobe" / "web" / "downloads"
             / "CalceWardrobe.apk").exists()
        )

    def test_android_assets_and_download_routes_use_expected_content_types(self):
        for path, content_type in (
            ("/manifest.webmanifest", "application/manifest+json; charset=utf-8"),
            ("/sw.js", "text/javascript; charset=utf-8"),
            ("/offline.html", "text/html; charset=utf-8"),
        ):
            with self.subTest(path=path):
                response = _FakeContentRequestHandler("")
                response.path = path
                MedidasRequestHandler.do_GET(response)
                self.assertEqual(response.response_status, 200)
                self.assertEqual(
                    response.response_headers["Content-Type"],
                    content_type,
                )
                if path in {"/sw.js", "/manifest.webmanifest"}:
                    self.assertEqual(
                        response.response_headers["Cache-Control"],
                        "no-cache",
                    )

        response = _FakeContentRequestHandler("")
        response.path = "/downloads/CalceWardrobe.apk"
        MedidasRequestHandler.do_GET(response)
        self.assertEqual(response.response_status, 302)
        self.assertEqual(
            response.response_headers["Location"],
            "https://github.com/MumiXxXMaker/Proyecto-Principal/releases/latest/"
            "download/CalceWardrobe.apk",
        )
        self.assertNotIn("Content-Type", response.response_headers)

    def test_service_worker_only_caches_the_static_offline_fallback(self):
        project = Path(__file__).resolve().parents[1]
        service_worker = (project / "web" / "sw.js").read_text(
            encoding="utf-8"
        )
        offline_page = (project / "web" / "offline.html").read_text(
            encoding="utf-8"
        )
        app_page = renderizar_pagina({})
        self.assertIn('cache.add("/offline.html")', service_worker)
        self.assertNotIn("cache.put(", service_worker)
        self.assertNotIn("cache.addAll(", service_worker)
        self.assertIn("<h1>No hay conexión a internet</h1>", offline_page)
        self.assertIn('<a href="/">Inténtelo de nuevo</a>', offline_page)
        self.assertIn('data-connection-guard', app_page)
        self.assertIn('data-connection-retry>Inténtelo de nuevo</button>', app_page)
        self.assertIn(
            '<script src="/connectivity.js?v=connection-guard-1" defer></script>',
            app_page,
        )

    def test_static_assets_reuse_gzip_and_skip_compressing_images(self):
        with tempfile.TemporaryDirectory() as directory:
            asset = Path(directory) / "app.js"
            content = b"const repeated = 'static response';\n" * 100
            asset.write_bytes(content)
            cache_hits = _cached_gzip_static_asset.cache_info().hits
            cache_control = "public, max-age=31536000, immutable"

            first_response = _FakeContentRequestHandler("gzip")
            MedidasRequestHandler._send_static_file(
                first_response,
                asset,
                "text/javascript; charset=utf-8",
                cache_control=cache_control,
            )
            second_response = _FakeContentRequestHandler("gzip")
            MedidasRequestHandler._send_static_file(
                second_response,
                asset,
                "text/javascript; charset=utf-8",
                cache_control=cache_control,
            )

            self.assertEqual(first_response.response_status, 200)
            self.assertEqual(
                first_response.response_headers["Cache-Control"],
                cache_control,
            )
            self.assertEqual(
                gzip.decompress(first_response.wfile.getvalue()),
                content,
            )
            self.assertEqual(
                gzip.decompress(second_response.wfile.getvalue()),
                content,
            )
            self.assertEqual(
                _cached_gzip_static_asset.cache_info().hits,
                cache_hits + 1,
            )

            updated_content = b"const updated = 'new static response';\n" * 100
            asset.write_bytes(updated_content)
            updated_response = _FakeContentRequestHandler("gzip")
            MedidasRequestHandler._send_static_file(
                updated_response,
                asset,
                "text/javascript; charset=utf-8",
                cache_control=cache_control,
            )
            self.assertEqual(
                gzip.decompress(updated_response.wfile.getvalue()),
                updated_content,
            )

            image_response = _FakeContentRequestHandler("gzip")
            MedidasRequestHandler._send_content(
                image_response,
                b"\x89PNG" + b"\x00" * 2048,
                "image/png",
            )
            self.assertNotIn("Content-Encoding", image_response.response_headers)

    def test_responses_include_security_headers_and_render_hsts(self):
        response = _FakeContentRequestHandler("")
        with patch("web.servidor.IS_RENDER", True):
            MedidasRequestHandler._send_content(
                response,
                b"ok",
                "text/plain; charset=utf-8",
            )

        self.assertEqual(
            response.response_headers["X-Content-Type-Options"],
            "nosniff",
        )
        self.assertEqual(response.response_headers["X-Frame-Options"], "DENY")
        self.assertEqual(
            response.response_headers["Referrer-Policy"],
            "strict-origin-when-cross-origin",
        )
        self.assertEqual(
            response.response_headers["Strict-Transport-Security"],
            "max-age=31536000",
        )
        self.assertIn(
            "frame-ancestors 'none'",
            response.response_headers["Content-Security-Policy"],
        )

    def test_private_image_upload_normalizes_images_and_restricts_user_paths(self):
        source = BytesIO()
        Image.new("RGBA", (2300, 1600), (20, 40, 60, 120)).save(
            source, format="PNG"
        )

        normalized = _canonicalize_private_image(source.getvalue())

        with Image.open(BytesIO(normalized)) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertLessEqual(max(image.size), 2048)
        self.assertTrue(
            _private_image_path_belongs_to_user(
                "user-123/calce-photos/photo-1", "user-123"
            )
        )
        self.assertTrue(
            _private_image_path_belongs_to_user(
                "user-123/saved-garments/photo-1.jpg", "user-123"
            )
        )
        self.assertFalse(
            _private_image_path_belongs_to_user(
                "another-user/avatar", "user-123"
            )
        )
        self.assertFalse(
            _private_image_path_belongs_to_user(
                "user-123/../avatar", "user-123"
            )
        )
        with self.assertRaises(ValueError):
            _canonicalize_private_image(b"not an image")
        avif_source = BytesIO()
        Image.new("RGB", (32, 32), "navy").save(avif_source, format="AVIF")
        normalized_avif = _canonicalize_private_image(avif_source.getvalue())
        with Image.open(BytesIO(normalized_avif)) as image:
            self.assertEqual(image.format, "JPEG")

    def test_supabase_cdn_version_matches_the_npm_lockfile(self):
        project = Path(__file__).resolve().parents[2]
        app_script = (project / "Calce Wardrobe" / "web" / "app.js")
        package_lock = json.loads(
            (project / "package-lock.json").read_text(encoding="utf-8")
        )
        locked_version = package_lock["packages"][
            "node_modules/@supabase/supabase-js"
        ]["version"]

        self.assertIn(
            f"@supabase/supabase-js@{locked_version}/+esm",
            app_script.read_text(encoding="utf-8"),
        )

    def test_signup_email_confirmation_uses_link_and_can_be_resent(self):
        project = Path(__file__).resolve().parents[1]
        page = renderizar_pagina({"view": "account"})
        app_script = (project / "web" / "app.js").read_text(encoding="utf-8")

        self.assertIn('data-supabase-email-confirmation hidden', page)
        self.assertIn("Pulsa el enlace del correo para confirmar tu cuenta.", page)
        self.assertIn("data-supabase-resend-email-confirmation", page)
        self.assertNotIn("supabase-email-otp-code", page)
        self.assertIn("detectSessionInUrl: true", app_script)
        self.assertIn('key.endsWith(authCodeVerifierSuffix)', app_script)
        self.assertIn("authCodeVerifierLifetimeMs = 24 * 60 * 60 * 1000", app_script)
        self.assertIn("window.localStorage.setItem(key, value)", app_script)
        self.assertIn("window.location.assign(authReturnUrl)", app_script)
        self.assertNotIn("supabaseClient.auth.verifyOtp({", app_script)
        self.assertIn('type: "signup"', app_script)
        self.assertIn("supabaseClient.auth.resend({", app_script)

    def test_hcaptcha_site_key_is_escaped_and_csp_allows_widget(self):
        with patch("web.servidor.SUPABASE_CAPTCHA_SITE_KEY", 'site-key" onload="bad'):
            page = renderizar_pagina({"view": "account"})
        response = _FakeContentRequestHandler("")
        response._send_content("", "text/html; charset=utf-8")
        self.assertIn(
            'name="supabase-captcha-site-key" content="site-key&quot; onload=&quot;bad"',
            page,
        )
        self.assertIn('data-supabase-captcha hidden', page)
        csp = response.response_headers["Content-Security-Policy"]
        self.assertIn("https://*.hcaptcha.com", csp)
        self.assertIn("frame-src", csp)

    def test_signup_returns_to_sign_in_after_sending_confirmation_link(self):
        project = Path(__file__).resolve().parents[1]
        app_script = (project / "web" / "app.js").read_text(encoding="utf-8")
        signup_handler = app_script.split(
            'signUpButton.addEventListener("click", async () => {', 1
        )[1].split('passwordResetButton?.addEventListener', 1)[0]

        self.assertIn('else if (!data.session)', signup_handler)
        self.assertIn('setAuthMode("sign-in");', signup_handler)
        self.assertIn("Cuenta creada. Confirma tu correo", signup_handler)
        self.assertIn("iniciarás sesión automáticamente.", signup_handler)
        self.assertNotIn("showEmailConfirmationPrompt(values.email)", signup_handler)

    def test_existing_email_signup_does_not_show_confirmation_success(self):
        project = Path(__file__).resolve().parents[1]
        app_script = (project / "web" / "app.js").read_text(encoding="utf-8")

        self.assertIn("data.user?.identities?.length === 0", app_script)
        self.assertIn(
            'error.code === "email_exists" || error.code === "user_already_exists"',
            app_script,
        )
        self.assertIn('setAuthMode("sign-in");', app_script)
        self.assertIn("Si ya tienes una cuenta, inicia sesión", app_script)

    def test_service_role_key_is_not_rendered_to_the_browser(self):
        with patch(
            "web.servidor.SUPABASE_SERVICE_ROLE_KEY",
            "server-only-test-secret",
        ):
            page = renderizar_pagina({})

        self.assertNotIn("server-only-test-secret", page)

    def test_required_clamav_fails_closed_when_not_configured(self):
        with patch("web.servidor.CLAMAV_HOST", ""), \
                patch("web.servidor.CLAMAV_REQUIRED", True):
            with self.assertRaises(RuntimeError):
                _scan_private_image_with_clamav(b"image-bytes")

    def test_private_image_endpoint_stores_only_authenticated_user_jpeg(self):
        user = {"id": "user-123"}
        handler = _FakeImageRequestHandler(_jpeg_fixture(), "user-123/avatar", "true")
        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "public-key"), \
                patch("web.servidor.SUPABASE_SERVICE_ROLE_KEY", "server-key"), \
                patch("web.servidor._supabase_user_for_token", return_value=user), \
                patch("web.servidor._scan_private_image_with_clamav"), \
                patch("web.servidor.urlopen", return_value=_FakeResponse(b"{}")) as upload:
            MedidasRequestHandler._post_private_image(handler)

        self.assertEqual(handler.responses, [
            ({"path": "user-123/avatar", "content_type": "image/jpeg"}, 200)
        ])
        request = upload.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer server-key")
        self.assertEqual(request.get_header("Content-type"), "image/jpeg")
        with Image.open(BytesIO(request.data)) as image:
            self.assertEqual(image.format, "JPEG")

    def test_private_image_endpoint_uses_secret_api_key_without_bearer_token(self):
        secret_key = "sb_secret_server-test-key"
        handler = _FakeImageRequestHandler(_jpeg_fixture(), "user-123/avatar", "true")
        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "public-key"), \
                patch("web.servidor.SUPABASE_SERVICE_ROLE_KEY", secret_key), \
                patch(
                    "web.servidor._supabase_user_for_token",
                    return_value={"id": "user-123"},
                ), \
                patch("web.servidor._scan_private_image_with_clamav"), \
                patch(
                    "web.servidor._canonicalize_private_image",
                    return_value=b"normalized-jpeg",
                ), \
                patch("web.servidor.urlopen", return_value=_FakeResponse(b"{}")) as upload:
            MedidasRequestHandler._post_private_image(handler)

        request = upload.call_args.args[0]
        self.assertEqual(request.get_header("Apikey"), secret_key)
        self.assertIsNone(request.get_header("Authorization"))

    def test_private_image_endpoint_rejects_another_users_path(self):
        handler = _FakeImageRequestHandler(
            _jpeg_fixture(), "another-user/avatar", "true"
        )
        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "public-key"), \
                patch("web.servidor.SUPABASE_SERVICE_ROLE_KEY", "server-key"), \
        patch(
            "web.servidor._supabase_user_for_token",
            return_value={"id": "user-123"},
        ), \
                patch("web.servidor.urlopen") as upload:
            MedidasRequestHandler._post_private_image(handler)

        self.assertEqual(handler.responses[0][1], 403)
        upload.assert_not_called()

    def start_server(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), MedidasRequestHandler)
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        return server

    def test_health_check_returns_ok(self):
        server = self.start_server()

        with urlopen(f"http://127.0.0.1:{server.server_port}/healthz") as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), b"ok")

    def test_native_app_config_exposes_only_public_supabase_settings(self):
        server = self.start_server()

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.SUPABASE_SERVICE_ROLE_KEY", "server-secret"):
            with urlopen(
                f"http://127.0.0.1:{server.server_port}/api/mobile/v1/config"
            ) as response:
                payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(payload, {
            "api_version": 1,
            "supabase_url": "https://supabase.example",
            "supabase_publishable_key": "publishable-key",
        })
        self.assertNotIn("server-secret", json.dumps(payload))

    def test_saved_outfits_filter_by_folder_without_occasion_or_weather_fields(self):
        page = renderizar_pagina({"view": "try-on"})
        folder_filter = page.split(
            "data-vton-saved-outfit-filter-folder", 1
        )[1].split("</select>", 1)[0]
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")
        folder_filter_update = app_script.split(
            "if (tryOnSavedOutfitFolderFilter) {", 1
        )[1].split("const updateSavedOutfitCount", 1)[0]

        self.assertIn('name="occasion"', page)
        self.assertIn('name="weather"', page)
        self.assertIn("Días fríos", page)
        self.assertIn("Trabajo", page)
        self.assertIn("Eventos", page)
        self.assertNotIn("data-vton-saved-outfit-filter-occasion", page)
        self.assertNotIn("data-vton-saved-outfit-filter-weather", page)
        self.assertIn("data-vton-saved-outfit-filter-folder", page)
        self.assertNotIn("Sin carpeta", folder_filter)
        self.assertNotIn('new Option("Sin carpeta", "")', folder_filter_update)
        self.assertNotIn('selectedFolder === ""', folder_filter_update)

    def test_saved_calce_profile_details_are_an_overlay_tooltip(self):
        page = renderizar_pagina({"view": "try-on"})
        styles = (
            Path(__file__).resolve().parents[1] / "web" / "styles.css"
        ).read_text(encoding="utf-8")
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")
        tooltip_styles = styles.split(
            ".calce-saved-photo-tooltip {", 1
        )[1].split("}", 1)[0]

        self.assertIn(
            'aria-describedby="vton-saved-calce-photo-tooltip"',
            page,
        )
        self.assertIn(
            'aria-describedby="calce-saved-photo-tooltip"',
            page,
        )
        self.assertIn("data-calce-saved-photos-select", page)
        self.assertIn("data-vton-saved-calce-photos-select", page)
        self.assertIn("select.hidden = true", app_script)
        self.assertIn("position: fixed;", tooltip_styles)
        self.assertIn(
            ".calce-saved-photo-picker-option:hover",
            styles,
        )
        self.assertIn(
            ".calce-saved-photo-picker-option:focus-visible",
            styles,
        )
        self.assertIn('setAttribute("role", "listbox")', app_script)
        self.assertIn(
            "showSavedCalcePhotoTooltip(select, option.dataset.value, option)",
            app_script,
        )
        self.assertNotIn(
            '.calce-saved-photos-selector[data-has-selection="true"]',
            styles,
        )

    def test_web_app_is_not_embedded_in_the_native_android_app(self):
        page = renderizar_pagina({"view": "try-on"})
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")

        self.assertIn("data-vton-saved-calce-description", page)
        self.assertIn(
            "Selecciona un perfil para usar su foto, medidas y paleta en el Probador.",
            page,
        )
        self.assertNotIn("isAndroidApp", app_script)
        self.assertNotIn("calce-android-app", app_script)

    def test_saved_garment_plus_replaces_selection_in_same_category(self):
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")
        plus_handler = app_script.split(
            'selectButton.addEventListener("click", () => {',
            1,
        )[1].split("actions.append(selectButton);", 1)[0]

        self.assertIn(
            "if (selectedGarment.category === garment.category)",
            plus_handler,
        )
        self.assertIn(
            "nextSelection.delete(selectedGarment.id);",
            plus_handler,
        )
        self.assertIn("nextSelection.add(garment.id);", plus_handler)

    def test_my_garments_supports_saved_categories_and_outfit_creation(self):
        page = renderizar_pagina({"view": "try-on"})
        closet = page.split('data-try-on-tab-panel="closet"', 1)[1]
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")
        style_sheet = (
            Path(__file__).resolve().parents[1] / "web" / "styles.css"
        ).read_text(encoding="utf-8")

        self.assertIn('data-vton-custom-garment-save disabled', closet)
        self.assertIn(
            'class="matices-upload-box try-on-photo-picker '
            'try-on-custom-garment-save" type="button" '
            'data-vton-custom-garment-save disabled',
            closet,
        )
        self.assertIn(
            '.try-on-photo-actions[data-vton-custom-garment-actions] '
            '.try-on-photo-picker[for="vton-custom-garment-camera"],\n'
            '.try-on-photo-actions[data-vton-custom-garment-actions] '
            '.try-on-photo-picker[for="vton-custom-garment-gallery"] '
            '{ border: 1px solid var(--green-deep); '
            'color: #fff; background: var(--green-deep); }',
            style_sheet,
        )
        self.assertIn(
            '.try-on-custom-garment-save {\n'
            '  width: 100%;\n'
            '  border: 1px solid var(--accent-dark);\n'
            '  color: #fff;\n'
            '  background: var(--accent-dark);\n'
            '  font-family: inherit;\n'
            '}',
            style_sheet,
        )
        self.assertIn('data-vton-custom-garment-drop-zone', closet)
        self.assertIn("arrastra una imagen aquí", closet)
        self.assertIn("data-vton-saved-calce-photos-select", page)
        self.assertIn("data-vton-saved-calce-photos-status", page)
        self.assertIn('data-vton-saved-garments="upper_body"', closet)
        self.assertIn('data-vton-saved-garments="lower_body"', closet)
        self.assertIn(
            '<ul class="closet-garment-legend" '
            'aria-label="Significado de los símbolos">',
            closet,
        )
        for symbol, meaning in (
            ("↻", "Probar la prenda"),
            ("+", "Seleccionar para un conjunto"),
            ("✓", "Prenda seleccionada; tocar para quitarla"),
            ("-", "Retirar de Mis Prendas"),
        ):
            self.assertIn(f">{symbol}</span>", closet)
            self.assertIn(meaning, closet)
        self.assertIn(
            'selectButton.dataset.vtonClosetGarmentSelect = "";',
            app_script,
        )
        self.assertIn(
            'selectTooltip.className = "closet-garment-image-tooltip";',
            app_script,
        )
        self.assertIn(
            'selectButton.setAttribute(\n            "aria-describedby",\n            selectTooltip.id,\n          );',
            app_script,
        )
        self.assertIn(
            'if (garment.category === "upper_body" '
            '|| garment.category === "lower_body")',
            app_script,
        )
        self.assertIn('selectButton.addEventListener("click"', app_script)
        self.assertIn(
            'button.textContent = selected ? "✓" : "+";',
            app_script,
        )
        self.assertIn(
            'button.setAttribute("aria-pressed", String(selected));',
            app_script,
        )
        self.assertIn(
            "setClosetOutfitGarmentSelection(nextSelection);",
            app_script,
        )
        self.assertIn(
            'list.querySelectorAll("[data-vton-closet-garment-select]")',
            app_script,
        )
        self.assertIn(
            '.closet-garment-card .closet-garment-select[aria-pressed="true"]',
            style_sheet,
        )
        self.assertIn(".closet-garment-legend {", style_sheet)
        self.assertIn(
            ".closet-garment-select:hover .closet-garment-image-tooltip",
            style_sheet,
        )
        self.assertIn(
            ".closet-garment-select:focus-visible .closet-garment-image-tooltip",
            style_sheet,
        )
        self.assertIn(
            'name.className = "closet-garment-name-tooltip-trigger";',
            app_script,
        )
        self.assertIn('name.setAttribute("aria-describedby", tooltipId);', app_script)
        self.assertIn(
            'tooltip.className = "closet-garment-image-tooltip";',
            app_script,
        )
        self.assertIn('tooltip.append(image, tooltipName);', app_script)
        self.assertIn('image.src = imageUrl;', app_script)
        self.assertIn(".closet-garment-name-tooltip-trigger:hover", style_sheet)
        self.assertIn(".closet-garment-name-tooltip-trigger:focus", style_sheet)
        self.assertIn("Prenda Superior", closet)
        self.assertIn("Prenda Inferior", closet)
        self.assertIn('data-vton-closet-outfit-form', closet)
        self.assertIn('data-vton-closet-outfit-name', closet)
        self.assertIn('data-vton-closet-outfit-garments', closet)
        self.assertIn('class="closet-outfit-category-card"', closet)
        self.assertIn("Prendas superiores", closet)
        self.assertIn("Prendas inferiores", closet)
        self.assertIn("Prendas completas", closet)
        self.assertIn('data-vton-closet-outfit-options="upper_body"', closet)
        self.assertIn('data-vton-closet-outfit-options="lower_body"', closet)
        self.assertIn('data-vton-closet-outfit-options="dresses"', closet)
        self.assertIn('data-vton-closet-outfit-dialog', closet)
        self.assertIn(
            '<h2 id="closet-outfit-builder-title">Seleccionar prendas</h2>',
            closet,
        )
        self.assertIn('data-vton-closet-outfit-close', closet)
        self.assertIn('data-vton-closet-outfit-cancel', closet)
        self.assertIn(
            'tryOnClosetOutfitOpen?.addEventListener("click"',
            app_script,
        )
        self.assertIn("tryOnClosetOutfitDialog?.showModal();", app_script)
        self.assertIn(
            ".try-on-closet-management { display: grid; grid-template-columns: minmax(0, 1fr);",
            style_sheet,
        )
        self.assertIn(
            "grid-template-columns: repeat(2, minmax(0, 1fr));",
            style_sheet,
        )
        self.assertIn(
            ".closet-outfit-category-card:last-child { grid-column: 1 / -1; }",
            style_sheet,
        )
        self.assertIn(
            ".closet-outfit-garment-groups { grid-template-columns: 1fr; }",
            style_sheet,
        )
        self.assertIn(
            ".closet-outfit-garment-options { display: grid; grid-template-columns: 1fr; align-content: start; gap: 3px; min-height: 0; padding: 2px 6px; }",
            style_sheet,
        )
        self.assertIn(
            ".closet-outfit-category-card h3 { margin: 0; padding: 4px 8px;",
            style_sheet,
        )
        self.assertIn("min-height: 18px;", style_sheet)
        self.assertNotIn("Selecciona prendas guardadas;", closet)
        self.assertNotIn("Puedes combinar prendas superiores, inferiores y completas.", closet)
        self.assertIn('role", "tooltip"', app_script)
        self.assertIn("Vista previa de ${garment.name}", app_script)
        self.assertIn('option = document.createElement("button");', app_script)
        self.assertIn('option.type = "button";', app_script)
        self.assertIn("option.dataset.garmentId = garment.id;", app_script)
        self.assertIn('"aria-pressed"', app_script)
        self.assertIn('option.addEventListener("click"', app_script)
        self.assertIn("option.append(name, tooltip);", app_script)
        self.assertNotIn('checkbox.name = "garments";', app_script)
        self.assertIn(
            '.closet-outfit-garment-option[aria-pressed="true"]',
            app_script,
        )
        self.assertIn(
            '.closet-outfit-garment-option[aria-pressed="true"] {',
            style_sheet,
        )
        self.assertNotIn(".closet-outfit-garment-option input", style_sheet)
        self.assertIn('data-vton-closet-outfit-folder', closet)
        self.assertIn('new Option("+ Crear carpeta", "")', app_script)
        self.assertIn('selectedOption?.dataset.action === "create-folder"', app_script)
        self.assertIn('tryOnClosetOutfitFolder.value = savedFolder;', app_script)
        save_garment = app_script.split(
            "const saveCurrentClosetGarment = async () => {", 1
        )[1].split("const setCustomGarmentPreview", 1)[0]
        self.assertLess(
            save_garment.index("await writeClosetGarment(garment);"),
            save_garment.index("clearCustomGarmentPreview();"),
        )
        self.assertIn("Ya puedes cargar otra imagen.", save_garment)
        self.assertIn('deleteButton.textContent = "-";', app_script)
        self.assertIn('useButton.textContent = "↻";', app_script)
        self.assertIn('actions.append(deleteButton, useButton);', app_script)
        self.assertIn('card.append(name, actions);', app_script)
        self.assertIn("const deleteClosetGarment = async id => {", app_script)
        self.assertIn("Se conservaron los conjuntos asociados", app_script)
        custom_garment_form = closet.split(
            'id="closet-garment-title"', 1
        )[1].split("</section>", 1)[0]
        self.assertLess(
            custom_garment_form.index("Nombre de la prenda"),
            custom_garment_form.index("Tomar foto"),
        )
        self.assertLess(
            custom_garment_form.index("Tipo de prenda"),
            custom_garment_form.index("Tomar foto"),
        )
        self.assertLess(
            closet.index("Tomar foto"),
            closet.index("Elegir foto"),
        )

    def test_create_closet_outfit_button_opens_dialog_next_to_saved_outfits(self):
        page = renderizar_pagina({"view": "try-on"})
        closet = page.split('data-try-on-tab-panel="closet"', 1)[1]
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")

        try_button = closet.index(
            'data-vton-custom-generate disabled>Probar mi prenda</button>'
        )
        saved_outfits_button = closet.index(
            'data-vton-open-saved-outfits="closet"'
        )
        create_outfit_button = closet.index(
            'data-vton-closet-outfit-open aria-haspopup="dialog" '
            'aria-controls="vton-closet-outfit-dialog">Seleccionar prendas</button>'
        )
        self.assertLess(try_button, create_outfit_button)
        self.assertLess(create_outfit_button, saved_outfits_button)
        self.assertIn('data-vton-closet-outfit-dialog', closet)
        self.assertIn('data-vton-closet-outfit-form', closet)
        self.assertIn('data-vton-closet-outfit-name', closet)
        self.assertIn('data-vton-closet-outfit-options="upper_body"', closet)
        self.assertIn('data-vton-closet-outfit-options="lower_body"', closet)
        self.assertIn('data-vton-closet-outfit-options="dresses"', closet)
        self.assertIn('data-vton-closet-outfit-occasion', closet)
        self.assertIn('data-vton-closet-outfit-weather', closet)
        self.assertIn('data-vton-closet-outfit-folder', closet)
        self.assertIn('data-vton-closet-outfit-close', closet)
        self.assertIn('data-vton-closet-outfit-cancel', closet)
        self.assertIn('data-vton-closet-outfit-try-on disabled', closet)
        self.assertIn('data-vton-closet-outfit-save disabled', closet)
        self.assertIn("exactamente una prenda superior y una inferior", closet)
        self.assertIn(
            'tryOnClosetOutfitOpen?.addEventListener("click"',
            app_script,
        )
        self.assertIn(
            'tryOnClosetOutfitTryOnButton?.addEventListener("click"',
            app_script,
        )
        self.assertIn("tryOnClosetOutfitDialog?.showModal();", app_script)

    def test_closet_selection_popup_can_try_one_garment_or_a_top_bottom_pair(self):
        page = renderizar_pagina({"view": "try-on"})
        closet = page.split('data-try-on-tab-panel="closet"', 1)[1]
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")
        try_button_handler = app_script.split(
            'tryOnClosetOutfitTryOnButton?.addEventListener("click", () => {',
            1,
        )[1].split(
            'tryOnGenerateButton?.addEventListener("click", async () => {',
            1,
        )[0]

        self.assertIn(
            'data-vton-closet-outfit-try-on disabled>Probar selección</button>',
            closet,
        )
        self.assertIn(
            "const canTryClosetGarments = garments => garments.length === 1",
            app_script,
        )
        self.assertIn("if (!canTryClosetGarments(selectedGarments))", try_button_handler)
        self.assertIn("runCustomGarmentTryOn(", try_button_handler)

    def test_selected_saved_upper_and_lower_garments_can_be_tried_together(self):
        page = renderizar_pagina({"view": "try-on"})
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")
        try_button_handler = app_script.split(
            'tryOnCustomGenerateButton?.addEventListener("click", () => {',
            1,
        )[1].split(
            'tryOnClosetOutfitTryOnButton?.addEventListener("click"',
            1,
        )[0]

        self.assertNotIn(
            "Usa + para seleccionar una prenda superior y una inferior",
            page,
        )
        self.assertIn(
            'data-vton-custom-status role="status" aria-live="polite"></p>',
            page,
        )
        self.assertIn("selectedClosetOutfitGarmentIds()", try_button_handler)
        self.assertIn('garment.category === "upper_body"', try_button_handler)
        self.assertIn('garment.category === "lower_body"', try_button_handler)
        self.assertIn("runCustomGarmentTryOn(", try_button_handler)
        self.assertIn("selectedGarments.map(garment => ({", try_button_handler)
        self.assertIn("file: new File(", try_button_handler)

    def test_saved_outfits_are_independent_and_closet_garments_sort_by_name(self):
        page = renderizar_pagina({"view": "try-on"})
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")

        self.assertIn('data-vton-open-saved-outfits="store"', page)
        self.assertIn('data-vton-saved-outfit-count="store"', page)
        self.assertIn('data-vton-open-saved-outfits="closet"', page)
        self.assertIn('data-vton-saved-outfit-count="closet"', page)
        self.assertIn('source: "store"', app_script)
        self.assertIn('source: "closet"', app_script)
        self.assertIn(
            "outfit => outfit.source === activeSavedOutfitSource",
            app_script,
        )
        self.assertIn("closetGarmentNameCollator.compare", app_script)

        delete_handler = app_script.split(
            'deleteButton.textContent = "-";', 1
        )[1].split('actions.append(deleteButton, useButton);', 1)[0]
        self.assertNotIn("persistSavedOutfits(", delete_handler)
        self.assertNotIn("window.confirm(", delete_handler)
        self.assertIn("Se conservaron los conjuntos asociados", delete_handler)

    def test_existing_closet_outfits_can_add_garments_without_duplicate(self):
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")
        edit_action = app_script.split(
            'editButton.textContent = "Agregar prendas";',
            1,
        )[1].split(
            'const loadButton = document.createElement("button");',
            1,
        )[0]
        closet_submit = app_script.split(
            'tryOnClosetOutfitForm?.addEventListener("submit", async event =>',
            1,
        )[1].split(
            'tryOnClosetOutfitOpen?.addEventListener("click"',
            1,
        )[0]
        update_helper = app_script.split(
            "const updateSavedClosetOutfit = async outfit =>",
            1,
        )[1].split("const createSavedOutfitFolder = async folder =>", 1)[0]

        self.assertIn("editingSavedClosetOutfitId = outfit.id;", edit_action)
        self.assertIn("outfit.garments.map(garment => garment.id)", edit_action)
        self.assertIn("tryOnClosetOutfitDialog?.showModal();", edit_action)
        self.assertIn("if (isEditing)", closet_submit)
        self.assertIn("await updateSavedClosetOutfit(outfit);", closet_submit)
        self.assertIn("await persistSavedOutfit(outfit);", closet_submit)
        self.assertIn('.from("user_saved_outfits")\n      .update({', update_helper)
        self.assertIn(".eq(\"user_id\", account.user.id)", update_helper)
        self.assertIn(".eq(\"id\", outfit.id)", update_helper)

    def test_saving_outfit_closes_store_and_closet_dialogs(self):
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")
        store_submit = app_script.split(
            'tryOnSaveOutfitForm?.addEventListener("submit", async event =>',
            1,
        )[1].split(
            'tryOnClosetOutfitForm?.addEventListener("submit", async event =>',
            1,
        )[0]
        closet_submit = app_script.split(
            'tryOnClosetOutfitForm?.addEventListener("submit", async event =>',
            1,
        )[1].split(
            'tryOnClosetOutfitOpen?.addEventListener("click"',
            1,
        )[0]

        self.assertLess(
            store_submit.index("await persistSavedOutfit(outfit);"),
            store_submit.index("tryOnSaveOutfitDialog?.close();"),
        )
        self.assertLess(
            closet_submit.index("await persistSavedOutfit(outfit);"),
            closet_submit.index("tryOnClosetOutfitDialog?.close();"),
        )
        self.assertIn("tryOnCustomStatus.textContent", closet_submit)

    def test_saved_outfits_and_garments_sync_by_account_and_profile(self):
        project = Path(__file__).resolve().parents[1]
        app_script = (project / "web" / "app.js").read_text(encoding="utf-8")
        schema = (project / "supabase" / "schema.sql").read_text(encoding="utf-8")

        self.assertIn('from("user_saved_outfits")', app_script)
        self.assertIn('from("user_saved_outfit_folders")', app_script)
        self.assertIn('from("user_saved_garments")', app_script)
        self.assertIn("profile_id: account.profileId", app_script)
        self.assertIn("syncSavedClosetGarmentsForUser(account)", app_script)
        self.assertIn("image_path: savedGarment.image_path", app_script)
        self.assertNotIn('localStorage.getItem("calce-saved-outfits")', app_script)
        self.assertNotIn('localStorage.getItem("calce-saved-outfit-folders")', app_script)
        self.assertIn("create table if not exists public.user_saved_garments", schema)
        self.assertIn("create table if not exists public.user_saved_outfit_folders", schema)
        self.assertIn("create table if not exists public.user_saved_outfits", schema)
        self.assertIn("alter table public.user_saved_garments enable row level security", schema)
        self.assertIn("alter table public.user_saved_outfit_folders enable row level security", schema)
        self.assertIn(
            "profile_id uuid references public.user_calce_photos (id) on delete set null",
            schema,
        )
        self.assertIn("alter table public.user_saved_outfits enable row level security", schema)
        self.assertIn("profiles.user_id = (select auth.uid())", schema)

    def test_virtual_try_on_product_search_returns_catalog_matches(self):
        server = self.start_server()
        product = CATALOG_PRODUCTS[0]
        url = (
            f"http://127.0.0.1:{server.server_port}/api/vton-products"
            f"?search={quote(product.titulo)}"
        )

        with urlopen(url) as response:
            data = json.loads(response.read())

        self.assertTrue(
            any(item["product_url"] == product.url for item in data["products"])
        )

    def test_virtual_try_on_categories_follow_catalog_product_types(self):
        categories = {
            product.tipo_prenda: _virtual_try_on_category(product)
            for product in CATALOG_PRODUCTS
        }
        upper_types = (
            "Accesorio", "Bata", "Blazer", "Blusa", "Body", "Camisa",
            "Camisola", "Cardigan", "Chaleco", "Chaqueta", "Corset",
            "Enterito", "Kimono", "Parka", "Peto", "Pijama", "Polera",
            "Polerón", "Sweater", "Top",
        )
        lower_types = (
            "Buzo", "Calza", "Falda", "Jeans", "Pantalón", "Shorts",
        )

        for product_type in upper_types:
            self.assertEqual(categories[product_type], "upper_body")
        for product_type in lower_types:
            self.assertEqual(categories[product_type], "lower_body")
        self.assertEqual(categories["Vestido"], "dresses")
        for product_type in ("Ropa interior", "Ropa de playa", "Ropa"):
            self.assertEqual(categories[product_type], "excluded")

    def test_datatobiz_fallback_only_accepts_one_upper_garment(self):
        upper_product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
        )
        lower_product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "lower_body"
        )

        self.assertTrue(_supports_datatobiz_fallback((upper_product,)))
        self.assertFalse(_supports_datatobiz_fallback((lower_product,)))
        self.assertFalse(
            _supports_datatobiz_fallback((upper_product, lower_product))
        )

    def test_datatobiz_binary_image_response_becomes_data_url(self):
        image_source = _datatobiz_response_source(
            _FakeResponse(
                _jpeg_fixture(),
                {"Content-Type": "image/jpeg"},
            )
        )

        self.assertEqual(image_source[0], "result_image_data_url")
        self.assertTrue(image_source[1].startswith("data:image/jpeg;base64,"))

    def test_datatobiz_server_error_falls_back_to_clothes_pro(self):
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
        )
        datatobiz_error = HTTPError(
            "https://virtual-try-on2.p.rapidapi.com/clothes-virtual-tryon",
            502,
            "Bad Gateway",
            {},
            BytesIO(b'{"message":"upstream unavailable"}'),
        )

        with patch("web.servidor.RAPIDAPI_KEY", "primary-secret"), \
                patch(
                    "web.servidor._datatobiz_try_on",
                    side_effect=datatobiz_error,
                ), \
                patch(
                    "web.servidor._rapidapi_try_on",
                    return_value={"result_image_url": "https://image.example/result.jpg"},
                ) as fallback:
            result = _datatobiz_try_on_with_fallback(
                _jpeg_fixture(),
                product,
            )

        self.assertEqual(
            result["detail"],
            "Resultado Probador (respaldo Try on Clothes Pro)",
        )
        self.assertEqual(
            result["result_image_url"],
            "https://image.example/result.jpg",
        )
        fallback.assert_called_once()

    def test_automatic_try_on_falls_through_available_providers_in_order(self):
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
        )

        with patch("web.servidor.RAPIDAPI_KEY", "primary-secret"), \
                patch(
                    "web.servidor.DATATOBIZ_RAPIDAPI_KEY",
                    "datatobiz-secret",
                ), \
                patch("web.servidor.RAPIDAPI_DIFFUSION_KEY", "diffusion-secret"), \
                patch("web.servidor.RAPIDAPI_REFINER_KEY", ""), \
                patch("web.servidor.RAPIDAPI_VTON4_KEY", ""), \
                patch("web.servidor.RAPIDAPI_CLOTHING_TRYON_KEY", ""), \
                patch(
                    "web.servidor._rapidapi_try_on",
                    side_effect=ValueError("primary unavailable"),
                ) as primary, \
                patch(
                    "web.servidor._datatobiz_try_on",
                    side_effect=ValueError("DataToBiz unavailable"),
                ) as datatobiz, \
                patch(
                    "web.servidor._try_on_diffusion",
                    return_value={"result_image_url": "https://image.example/result.jpg"},
                ) as diffusion:
            result = _try_on_with_fallback(b"person", (product,))

        self.assertEqual(
            result["detail"],
            "Resultado Probador (respaldo Try-On Diffusion)",
        )
        primary.assert_called_once_with(b"person", (product,))
        datatobiz.assert_called_once_with(b"person", product)
        diffusion.assert_called_once_with(b"person", product)

    def test_catalog_type_filter_groups_and_omits_excluded_types(self):
        page = renderizar_pagina({"view": "catalog"})
        type_filter_start = page.index(
            '<label class="catalog-filter-field"><span>Tipo</span>'
            '<select data-catalog-type-filter>'
        )
        type_filter_end = page.index("</select>", type_filter_start)
        type_filter = page[type_filter_start:type_filter_end]

        self.assertIn('<optgroup label="Prendas superiores">', type_filter)
        self.assertIn('<optgroup label="Prendas inferiores">', type_filter)
        self.assertIn('<optgroup label="Vestidos">', type_filter)
        for excluded_type in ("Ropa interior", "Ropa de playa", "Ropa"):
            self.assertNotIn(f">{excluded_type}</option>", type_filter)

    def test_catalog_budget_and_result_format_appear_in_filters(self):
        page = renderizar_pagina({
            "view": "catalog",
            "budget": "55000",
            "budget_format": "outfits",
        })

        self.assertIn("Presupuesto total (CLP)", page)
        self.assertIn('data-catalog-budget value="55000"', page)
        self.assertIn(
            '<option value="outfits" selected>Conjuntos (superior + inferior)</option>',
            page,
        )
        self.assertIn('class="garment-catalog showing-budget-outfits"', page)
        self.assertIn('<input type="hidden" name="budget" value="55000">', page)
        self.assertIn(
            '<input type="hidden" name="budget_format" value="outfits">',
            page,
        )

    def test_virtual_try_on_resolves_saved_products_by_url(self):
        server = self.start_server()
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "lower_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        url = (
            f"http://127.0.0.1:{server.server_port}/api/vton-products"
            f"?product_url={quote(product.url, safe='')}"
        )

        with urlopen(url) as response:
            data = json.loads(response.read())

        self.assertEqual(len(data["products"]), 1)
        self.assertEqual(data["products"][0]["product_url"], product.url)
        self.assertEqual(data["products"][0]["category"], "lower_body")

    def test_virtual_try_on_places_garments_beside_photo_and_selector_below(self):
        panel = _virtual_try_on_panel()
        self.assertIn('data-try-on-tab="store">Tienda</button>', panel)
        self.assertIn('data-try-on-tab="closet">Mis Prendas</button>', panel)
        store_dialog_start = panel.index('id="vton-store-products-dialog"')
        store_dialog_end = panel.index("</dialog>", store_dialog_start)
        store_dialog = panel[store_dialog_start:store_dialog_end]
        self.assertIn(
            'data-vton-store-products-open aria-haspopup="dialog" '
            'aria-controls="vton-store-products-dialog"',
            panel,
        )
        self.assertIn('data-vton-store-products-count', panel)
        self.assertIn('data-vton-store-products-dialog', store_dialog)
        self.assertIn('data-vton-product-list aria-labelledby=', store_dialog)
        self.assertIn('data-vton-store-products-close', store_dialog)
        self.assertIn("prendas del catálogo que quieres probar", store_dialog)
        self.assertIn('data-try-on-tab-panel="store"', panel)
        self.assertIn('data-try-on-tab-panel="closet" hidden', panel)
        self.assertIn('<h2>Tu Foto</h2>', panel)
        self.assertIn('data-vton-photo-remove aria-label="Eliminar foto de Tu Foto"', panel)
        self.assertIn('class="try-on-person" data-vton-person-panel', panel)
        self.assertIn('data-vton-change-photo hidden>Cambiar foto', panel)
        self.assertNotIn('data-vton-return-home', panel)
        self.assertIn('data-vton-camera-open>Tomar foto</button>', panel)
        self.assertIn('data-vton-camera-panel hidden', panel)
        self.assertIn('data-vton-camera-video', panel)
        self.assertIn('data-vton-camera-capture>Capturar foto</button>', panel)
        self.assertIn('data-vton-camera-cancel>Cancelar</button>', panel)
        self.assertIn('data-vton-gallery-photo', panel)
        self.assertIn("<span>Elegir foto</span>", panel)
        self.assertIn('id="try-on-result-title">Resultado Probador</h2>', panel)
        self.assertIn('class="try-on-result-placeholder"', panel)
        self.assertNotIn("Recomendaciones", panel)
        self.assertNotIn("data-try-on-recommendations", panel)
        self.assertLess(
            panel.index('id="try-on-result-title">Resultado Probador</h2>'),
            panel.index('data-vton-result-frame'),
        )

        self.assertLess(
            panel.index("data-vton-person-preview"),
            panel.index("data-vton-output"),
        )
        self.assertLess(
            panel.index("data-vton-output"),
            panel.index("data-vton-product-list"),
        )
        self.assertLess(
            panel.index("data-vton-product-list"),
            panel.index("data-vton-generate"),
        )
        self.assertNotIn("Prendas a probar", panel)
        self.assertNotIn("data-vton-garment-list", panel)
        self.assertIn('data-vton-product-group="upper_body"', panel)
        self.assertIn('data-vton-product-group="lower_body"', panel)
        self.assertIn('data-vton-garment-tooltip role="tooltip"', panel)
        self.assertIn("data-vton-product-select multiple", panel)
        self.assertIn("superior y una inferior", panel)
        self.assertNotIn("data-vton-product-search", panel)
        self.assertNotIn("recorte de la parte superior de tu foto", panel)
        self.assertNotIn("se comparten con RapidAPI", panel)
        self.assertNotIn("Blusa Básica Pabilo", panel)
        self.assertIn('data-vton-custom-garment-camera', panel)
        self.assertIn('data-vton-custom-garment-gallery', panel)
        self.assertIn('data-vton-custom-garment-category', panel)
        self.assertIn('data-vton-custom-generate disabled', panel)
        self.assertIn("Try on Clothes Pro", panel)
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")
        self.assertIn(
            'tryOnStoreProductsOpenButton?.addEventListener("click"',
            app_script,
        )
        self.assertIn("tryOnStoreProductsDialog?.showModal();", app_script)
        self.assertIn("updateTryOnStoreProductsCount();", app_script)
        self.assertIn('data-vton-closet-person-preview', panel)
        self.assertIn('data-vton-closet-person-remove', panel)
        self.assertIn('data-vton-closet-person-drop-zone', panel)
        self.assertIn(
            'data-vton-closet-person-change hidden>Cambiar foto</button>',
            panel,
        )
        self.assertIn('data-vton-closet-person-camera', panel)
        self.assertIn('data-vton-closet-person-gallery', panel)
        self.assertIn('data-vton-closet-person-actions', panel)
        self.assertIn(
            "tryOnClosetPersonDropZone.hidden = false;",
            app_script,
        )
        self.assertIn(
            "tryOnClosetPersonChangeButton.hidden = true;",
            app_script,
        )
        self.assertIn(
            'tryOnClosetPersonChangeButton?.addEventListener("click", () => {',
            app_script,
        )
        self.assertIn(
            'tryOnSavedCalcePhotosSelect?.addEventListener("change", () => {',
            app_script,
        )
        self.assertIn(
            "showSelectedPhoto(file, true, false, true);",
            app_script,
        )
        self.assertIn("o arrastra una foto aquí", panel)
        self.assertIn(
            'alt="Foto personal seleccionada para Mis Prendas"',
            panel,
        )
        self.assertIn("seleccionaste en Tu Calce", panel)
        self.assertIn('data-vton-save-outfit-folder', panel)
        self.assertIn('data-vton-create-folder-form', panel)
        self.assertIn('data-vton-create-folder-open', panel)
        self.assertIn('data-vton-saved-outfit-filter-folder', panel)
        self.assertLess(
            panel.index("data-vton-output"),
            panel.index("data-vton-result"),
        )
        self.assertLess(
            panel.index("data-vton-result"),
            panel.index("data-vton-product-list"),
        )

    def test_try_on_person_photos_fit_inside_both_photo_frames(self):
        styles = (
            Path(__file__).resolve().parents[1] / "web" / "styles.css"
        ).read_text(encoding="utf-8")

        self.assertIn(
            ".try-on-person > [data-vton-person-preview] "
            "{ height: clamp(240px, 42vw, 420px);",
            styles,
        )
        self.assertIn(
            ".try-on-layout--person-hidden { grid-template-columns: minmax(0, 1fr); }",
            styles,
        )
        self.assertIn(".try-on-person[hidden] { display: none; }", styles)
        self.assertIn(
            ".try-on-closet-person-photo[hidden],\n"
            ".try-on-closet-person-change[hidden] { display: none; }",
            styles,
        )
        self.assertIn(
            ".try-on-closet-person-photo > [data-vton-closet-person-preview] "
            "{ height: clamp(240px, 32vw, 340px);",
            styles,
        )
        self.assertIn("object-fit: contain;", styles)
        self.assertIn("object-position: center;", styles)

    def test_my_garments_uses_the_photo_selected_in_tu_calce(self):
        app_script = (
            Path(__file__).resolve().parents[1] / "web" / "app.js"
        ).read_text(encoding="utf-8")

        self.assertIn(
            'const tuCalcePhotoSessionKey = "calce-tu-calce-photo-key";',
            app_script,
        )
        self.assertIn("optimizeTryOnPhoto(selectedTuCalcePhoto)", app_script)
        self.assertIn("showSelectedPhoto(file, true, true, false)", app_script)
        self.assertIn(
            "removeTryOnPhotoForSession(tuCalcePhotoSessionKey)",
            app_script,
        )

    def test_try_on_panel_omits_recommendations(self):
        page = renderizar_pagina({
            "view": "try-on",
            "waist": "72",
            "hip": "98",
            "preference": "regular",
        })
        try_on_panel = page.split(
            '<section id="try-on-panel"', 1
        )[1].split('<section id="profile-panel"', 1)[0]

        self.assertNotIn("Recomendaciones", try_on_panel)
        self.assertNotIn("data-try-on-recommendations", try_on_panel)

    def test_upper_body_reference_is_cropped_from_person_photo(self):
        crop = _upper_body_reference_image(_jpeg_fixture(300, 400))

        with Image.open(BytesIO(crop)) as image:
            self.assertEqual(image.size, (210, 192))

    def test_virtual_try_on_rejects_anonymous_requests(self):
        server = self.start_server()
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with self.assertRaises(HTTPError) as error:
            urlopen(request)

        self.assertEqual(error.exception.code, 401)

    def test_virtual_try_on_sends_person_and_top_images_to_rapidapi(self):
        server = self.start_server()
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        person_image = _jpeg_fixture()
        result_image_url = "https://images.example/result.jpg"
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "product_url": product.url,
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", "rapidapi-secret"), \
                patch(
                    "web.servidor.urlopen",
                    side_effect=[
                        _FakeResponse(b'{"id":"user-123"}'),
                        _FakeResponse(person_image),
                        _FakeResponse(b'{"error_code":0,"task_id":"task-123"}'),
                        _FakeResponse(
                            b'{"error_code":0,"task_status":1}'
                        ),
                        _FakeResponse(
                            b'{"error_code":0,"task_status":1}'
                        ),
                        _FakeResponse(
                            b'{"error_code":0,"task_status":1}'
                        ),
                        _FakeResponse(
                            b'{"error_code":0,"task_status":1}'
                        ),
                        _FakeResponse(
                            json.dumps(
                                {
                                    "error_code": 0,
                                    "task_status": 2,
                                    "output": {"image_url": result_image_url},
                                }
                            ).encode("utf-8")
                        ),
                    ],
                ) as requests, \
                patch("web.servidor.time.sleep") as sleep:
            with urlopen(request) as response:
                data = json.loads(response.read())

        self.assertEqual(data["status"], "success")
        self.assertEqual(data["result_image_url"], result_image_url)
        self.assertEqual(requests.call_count, 8)
        self.assertEqual(
            [sleep_call.args for sleep_call in sleep.call_args_list],
            [(1,), (2,), (2,), (5,)],
        )
        self.assertEqual(
            requests.call_args_list[1][0][0].full_url,
            CATALOG_IMAGES_BY_URL[product.url],
        )
        rapidapi_request = requests.call_args_list[2][0][0]
        self.assertEqual(
            rapidapi_request.full_url,
            "https://try-on-clothes-pro.p.rapidapi.com/"
            "portrait/editing/try-on-clothes-pro",
        )
        self.assertIn(b'name="task_type"\r\n\r\nasync', rapidapi_request.data)
        self.assertIn(b'name="resolution"\r\n\r\n1024', rapidapi_request.data)
        self.assertIn(
            b'name="person_image"; filename="person.jpg"',
            rapidapi_request.data,
        )
        self.assertIn(
            b'name="top_garment"; filename="top-garment.jpg"',
            rapidapi_request.data,
        )
        self.assertNotIn(b'name="bottom_garment"', rapidapi_request.data)
        self.assertEqual(
            requests.call_args_list[3][0][0].get_method(),
            "GET",
        )
        self.assertIn(
            "query-async-task-result?task_id=task-123",
            requests.call_args_list[7][0][0].full_url,
        )
        self.assertEqual(
            dict((key.lower(), value) for key, value in rapidapi_request.header_items())[
                "x-rapidapi-key"
            ],
            "rapidapi-secret",
        )
        self.assertEqual(
            dict((key.lower(), value) for key, value in rapidapi_request.header_items())[
                "x-rapidapi-host"
            ],
            "try-on-clothes-pro.p.rapidapi.com",
        )

    def test_virtual_try_on_accepts_a_user_garment_photo(self):
        server = self.start_server()
        person_image = _jpeg_fixture(320, 420)
        garment_image = _jpeg_fixture(420, 520)
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "garment_image_base64": base64.b64encode(
                        garment_image
                    ).decode("ascii"),
                    "garment_category": "upper_body",
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", "rapidapi-secret"), \
                patch(
                    "web.servidor._supabase_user_for_token",
                    return_value={"id": "user-123"},
                ), \
                patch(
                    "web.servidor._rapidapi_try_on_with_garments",
                    return_value={"result_image_url": "https://images.example/result.jpg"},
                ) as try_on:
            with urlopen(request) as response:
                data = json.loads(response.read())

        self.assertEqual(data["status"], "success")
        self.assertEqual(data["detail"], "Resultado Probador (Mis Prendas)")
        self.assertEqual(data["result_image_url"], "https://images.example/result.jpg")
        person, garments = try_on.call_args.args
        self.assertEqual(person[:2], b"\xff\xd8")
        self.assertEqual(set(garments), {"top_garment"})
        self.assertEqual(garments["top_garment"][0], "my-top-garment.jpg")
        self.assertEqual(garments["top_garment"][2], "image/jpeg")
        self.assertTrue(garments["top_garment"][1].startswith(b"\xff\xd8"))

    def test_virtual_try_on_combines_saved_upper_and_lower_garments(self):
        server = self.start_server()
        person_image = _jpeg_fixture(320, 420)
        upper_image = _jpeg_fixture(420, 520)
        lower_image = _jpeg_fixture(520, 420)
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "garments": [
                        {
                            "category": "upper_body",
                            "image_base64": base64.b64encode(
                                upper_image
                            ).decode("ascii"),
                        },
                        {
                            "category": "lower_body",
                            "image_base64": base64.b64encode(
                                lower_image
                            ).decode("ascii"),
                        },
                    ],
                    "provider": "automatic",
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", "rapidapi-secret"), \
                patch(
                    "web.servidor._supabase_user_for_token",
                    return_value={"id": "user-123"},
                ), \
                patch(
                    "web.servidor._rapidapi_try_on_with_garments",
                    return_value={
                        "result_image_url": "https://images.example/result.jpg"
                    },
                ) as try_on:
            with urlopen(request) as response:
                data = json.loads(response.read())

        self.assertEqual(data["status"], "success")
        self.assertEqual(data["detail"], "Resultado Probador (Try on Clothes Pro)")
        person, garments = try_on.call_args.args
        self.assertTrue(person.startswith(b"\xff\xd8"))
        self.assertEqual(set(garments), {"top_garment", "bottom_garment"})
        self.assertEqual(garments["top_garment"][0], "my-top-garment.jpg")
        self.assertEqual(garments["bottom_garment"][0], "my-bottom-garment.jpg")
        self.assertTrue(garments["top_garment"][1].startswith(b"\xff\xd8"))
        self.assertTrue(garments["bottom_garment"][1].startswith(b"\xff\xd8"))

    def test_virtual_try_on_rejects_duplicate_categories_in_a_custom_pair(self):
        server = self.start_server()
        image = base64.b64encode(_jpeg_fixture()).decode("ascii")
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": image,
                    "garments": [
                        {"category": "upper_body", "image_base64": image},
                        {"category": "upper_body", "image_base64": image},
                    ],
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch(
                    "web.servidor._supabase_user_for_token",
                    return_value={"id": "user-123"},
                ):
            with self.assertRaises(HTTPError) as response:
                urlopen(request)

        self.assertEqual(response.exception.code, 400)
        self.assertIn(
            "exactamente una prenda superior y una inferior",
            response.exception.read().decode("utf-8"),
        )

    def test_virtual_try_on_routes_user_garment_to_selected_provider(self):
        server = self.start_server()
        person_image = _jpeg_fixture(320, 420)
        garment_image = _jpeg_fixture(420, 520)
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "garment_image_base64": base64.b64encode(
                        garment_image
                    ).decode("ascii"),
                    "garment_category": "lower_body",
                    "provider": "vton4",
                    "gender": "man",
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_VTON4_KEY", "vton4-secret"), \
                patch(
                    "web.servidor._supabase_user_for_token",
                    return_value={"id": "user-123"},
                ), \
                patch(
                    "web.servidor._try_on_vton4_with_images",
                    return_value={
                        "result_image_data_url": "data:image/jpeg;base64,AA=="
                    },
                ) as try_on:
            with urlopen(request) as response:
                data = json.loads(response.read())

        self.assertEqual(data["status"], "success")
        self.assertEqual(data["detail"], "Resultado Probador (Mis Prendas)")
        try_on.assert_called_once()
        person, garment = try_on.call_args.args
        self.assertTrue(person.startswith(b"\xff\xd8"))
        self.assertTrue(garment.startswith(b"\xff\xd8"))

    def test_virtual_try_on_combines_one_upper_and_one_lower_garment(self):
        server = self.start_server()
        top_product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        bottom_product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "lower_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        person_image = _jpeg_fixture()
        top_image = _jpeg_fixture(320, 420)
        bottom_image = _jpeg_fixture(420, 320)
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "product_urls": [top_product.url, bottom_product.url],
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        download_barrier = threading.Barrier(2)

        def download_garment(image_url):
            download_barrier.wait(timeout=5)
            return (
                top_image
                if image_url == CATALOG_IMAGES_BY_URL[top_product.url]
                else bottom_image
            )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", "rapidapi-secret"), \
                patch(
                    "web.servidor._download_catalog_image",
                    side_effect=download_garment,
                ) as downloads, \
                patch(
                    "web.servidor.urlopen",
                    side_effect=[
                        _FakeResponse(b'{"id":"user-123"}'),
                        _FakeResponse(b'{"error_code":0,"task_id":"task-pair"}'),
                        _FakeResponse(
                            b'{"error_code":0,"task_status":2,'
                            b'"output":{"image_url":"https://images.example/result.jpg"}}'
                        ),
                    ],
                ) as requests:
            with urlopen(request) as response:
                data = json.loads(response.read())

        self.assertEqual(data["status"], "success")
        self.assertEqual(requests.call_count, 3)
        self.assertEqual(downloads.call_count, 2)
        self.assertEqual(
            {call.args[0] for call in downloads.call_args_list},
            {
                CATALOG_IMAGES_BY_URL[top_product.url],
                CATALOG_IMAGES_BY_URL[bottom_product.url],
            },
        )
        rapidapi_request = requests.call_args_list[1][0][0]
        self.assertIn(
            b'name="top_garment"; filename="top-garment.jpg"',
            rapidapi_request.data,
        )
        self.assertIn(
            b'name="bottom_garment"; filename="bottom-garment.jpg"',
            rapidapi_request.data,
        )

    def test_virtual_try_on_reports_rapidapi_rate_limit_without_retrying(self):
        server = self.start_server()
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        person_image = _jpeg_fixture()
        rapidapi_error = HTTPError(
            "https://try-on-clothes-pro.p.rapidapi.com/portrait/editing/"
            "try-on-clothes-pro",
            429,
            "Too Many Requests",
            {"Retry-After": "30"},
            BytesIO(b'{"message":"Rate limit exceeded"}'),
        )
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "product_url": product.url,
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", "rapidapi-secret"), \
                patch("web.servidor.DATATOBIZ_RAPIDAPI_KEY", "datatobiz-secret"), \
                patch("web.servidor.RAPIDAPI_DIFFUSION_KEY", ""), \
                patch("web.servidor.RAPIDAPI_REFINER_KEY", ""), \
                patch("web.servidor.RAPIDAPI_VTON4_KEY", ""), \
                patch("web.servidor.RAPIDAPI_CLOTHING_TRYON_KEY", ""), \
                patch(
                    "web.servidor._supports_datatobiz_fallback",
                    return_value=False,
                ), \
                patch(
                    "web.servidor.urlopen",
                    side_effect=[
                        _FakeResponse(b'{"id":"user-123"}'),
                        _FakeResponse(person_image),
                        rapidapi_error,
                    ],
                ) as requests:
            with self.assertRaises(HTTPError) as error:
                urlopen(request)
            response_data = json.loads(error.exception.read())

        self.assertEqual(error.exception.code, 429)
        self.assertIn("minuto/segundo", response_data["error"])
        self.assertIn("Rate limit exceeded", response_data["error"])
        self.assertIn("Reintenta después de: 30", response_data["error"])
        self.assertIn("no admite prendas inferiores", response_data["error"])
        self.assertEqual(requests.call_count, 3)

    def test_virtual_try_on_uses_datatobiz_after_primary_failure(self):
        server = self.start_server()
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        person_image = _jpeg_fixture()
        garment_image = _jpeg_fixture(320, 420)
        rapidapi_error = HTTPError(
            "https://try-on-clothes-pro.p.rapidapi.com/portrait/editing/"
            "try-on-clothes-pro",
            429,
            "Too Many Requests",
            {},
            BytesIO(b'{"message":"Rate limit exceeded"}'),
        )
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "product_url": product.url,
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", "rapidapi-secret"), \
                patch(
                    "web.servidor.DATATOBIZ_RAPIDAPI_KEY",
                    "datatobiz-secret",
                ), \
                patch(
                    "web.servidor._download_catalog_image",
                    return_value=garment_image,
                ) as downloads, \
                patch(
                    "web.servidor.urlopen",
                    side_effect=[
                        _FakeResponse(b'{"id":"user-123"}'),
                        rapidapi_error,
                        _FakeResponse(
                            b'{"image_url":"https://images.example/result.jpg"}',
                            {"Content-Type": "application/json"},
                        ),
                    ],
                ) as requests:
            with urlopen(request) as response:
                data = json.loads(response.read())

        self.assertEqual(data["status"], "success")
        self.assertEqual(
            data["detail"],
            "Resultado Probador (respaldo DataToBiz)",
        )
        self.assertEqual(
            data["result_image_url"],
            "https://images.example/result.jpg",
        )
        self.assertEqual(downloads.call_count, 2)
        self.assertEqual(requests.call_count, 3)
        primary_request = requests.call_args_list[1][0][0]
        fallback_request = requests.call_args_list[2][0][0]
        self.assertEqual(
            fallback_request.full_url,
            "https://virtual-try-on2.p.rapidapi.com/clothes-virtual-tryon",
        )
        self.assertIn(
            b'name="personImage"; filename="person.jpg"',
            fallback_request.data,
        )
        self.assertIn(
            b'name="clothImage"; filename="cloth.jpg"',
            fallback_request.data,
        )
        fallback_headers = {
            key.lower(): value for key, value in fallback_request.header_items()
        }
        self.assertEqual(
            fallback_headers["x-rapidapi-host"],
            "virtual-try-on2.p.rapidapi.com",
        )
        self.assertEqual(
            fallback_headers["x-rapidapi-key"],
            "datatobiz-secret",
        )
        self.assertEqual(
            primary_request.full_url,
            "https://try-on-clothes-pro.p.rapidapi.com/"
            "portrait/editing/try-on-clothes-pro",
        )

    def test_virtual_try_on_can_use_datatobiz_without_primary_key(self):
        server = self.start_server()
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        person_image = _jpeg_fixture()
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "product_url": product.url,
                    "provider": "datatobiz",
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", ""), \
                patch(
                    "web.servidor.DATATOBIZ_RAPIDAPI_KEY",
                    "datatobiz-secret",
                ), \
                patch(
                    "web.servidor._download_catalog_image",
                    return_value=_jpeg_fixture(320, 420),
                ), \
                patch(
                    "web.servidor.urlopen",
                    side_effect=[
                        _FakeResponse(b'{"id":"user-123"}'),
                        _FakeResponse(
                            b'{"image_url":"https://images.example/result.jpg"}',
                            {"Content-Type": "application/json"},
                        ),
                    ],
                ) as requests:
            with urlopen(request) as response:
                data = json.loads(response.read())

        self.assertEqual(data["status"], "success")
        self.assertEqual(data["detail"], "Resultado Probador (DataToBiz)")
        self.assertEqual(requests.call_count, 2)
        provider_request = requests.call_args_list[1][0][0]
        self.assertEqual(
            provider_request.full_url,
            "https://virtual-try-on2.p.rapidapi.com/clothes-virtual-tryon",
        )
        headers = {
            key.lower(): value for key, value in provider_request.header_items()
        }
        self.assertEqual(headers["x-rapidapi-key"], "datatobiz-secret")

    def test_datatobiz_direct_error_includes_provider_response_detail(self):
        server = self.start_server()
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        person_image = _jpeg_fixture()
        provider_error = HTTPError(
            "https://virtual-try-on2.p.rapidapi.com/clothes-virtual-tryon",
            502,
            "Bad Gateway",
            {},
            BytesIO(b'{"message":"upstream unavailable"}'),
        )
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "product_url": product.url,
                    "provider": "datatobiz",
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", ""), \
                patch(
                    "web.servidor.DATATOBIZ_RAPIDAPI_KEY",
                    "datatobiz-secret",
                ), \
                patch(
                    "web.servidor._download_catalog_image",
                    return_value=_jpeg_fixture(320, 420),
                ), \
                patch(
                    "web.servidor.urlopen",
                    side_effect=[
                        _FakeResponse(b'{"id":"user-123"}'),
                        provider_error,
                    ],
                ) as requests:
            with self.assertRaises(HTTPError) as error:
                urlopen(request)
            data = json.loads(error.exception.read())

        self.assertEqual(error.exception.code, 502)
        self.assertIn("DataToBiz rechazó la solicitud (HTTP 502)", data["error"])
        self.assertIn("upstream unavailable", data["error"])
        self.assertEqual(requests.call_count, 2)
        self.assertIn(
            "virtual-try-on2.p.rapidapi.com",
            requests.call_args_list[1][0][0].full_url,
        )

    def test_virtual_try_on_can_use_primary_without_datatobiz_fallback(self):
        server = self.start_server()
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        person_image = _jpeg_fixture()
        provider_error = HTTPError(
            "https://try-on-clothes-pro.p.rapidapi.com/portrait/editing/"
            "try-on-clothes-pro",
            429,
            "Too Many Requests",
            {},
            BytesIO(b'{"message":"monthly quota exceeded"}'),
        )
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "product_url": product.url,
                    "provider": "rapidapi",
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", "primary-secret"), \
                patch(
                    "web.servidor.DATATOBIZ_RAPIDAPI_KEY",
                    "datatobiz-secret",
                ), \
                patch(
                    "web.servidor.urlopen",
                    side_effect=[
                        _FakeResponse(b'{"id":"user-123"}'),
                        _FakeResponse(_jpeg_fixture(320, 420)),
                        provider_error,
                    ],
                ) as requests:
            with self.assertRaises(HTTPError) as error:
                urlopen(request)
            data = json.loads(error.exception.read())

        self.assertEqual(error.exception.code, 429)
        self.assertIn("Try on Clothes Pro", data["error"])
        self.assertIn("no se intenta DataToBiz", data["error"])
        self.assertEqual(requests.call_count, 3)
        self.assertIn(
            "try-on-clothes-pro.p.rapidapi.com",
            requests.call_args_list[2][0][0].full_url,
        )

    def test_virtual_try_on_uses_diffusion_with_an_independent_key(self):
        server = self.start_server()
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        person_image = _jpeg_fixture()
        diffusion_image = _jpeg_fixture(420, 600)
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "product_url": product.url,
                    "provider": "diffusion",
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", ""), \
                patch(
                    "web.servidor.RAPIDAPI_DIFFUSION_KEY",
                    "diffusion-secret",
                ), \
                patch(
                    "web.servidor._download_catalog_image",
                    return_value=_jpeg_fixture(320, 420),
                ), \
                patch(
                    "web.servidor.urlopen",
                    side_effect=[
                        _FakeResponse(b'{"id":"user-123"}'),
                        _FakeResponse(
                            diffusion_image,
                            {"Content-Type": "image/jpeg"},
                        ),
                    ],
                ) as requests:
            with urlopen(request) as response:
                data = json.loads(response.read())

        self.assertEqual(data["status"], "success")
        self.assertEqual(
            data["detail"],
            "Resultado Probador (Try-On Diffusion)",
        )
        self.assertTrue(data["result_image_data_url"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(requests.call_count, 2)
        diffusion_request = requests.call_args_list[1][0][0]
        self.assertEqual(
            diffusion_request.full_url,
            "https://try-on-diffusion.p.rapidapi.com/try-on-file",
        )
        self.assertIn(
            b'name="avatar_image"; filename="avatar.jpg"',
            diffusion_request.data,
        )
        self.assertIn(
            b'name="clothing_image"; filename="clothing.jpg"',
            diffusion_request.data,
        )
        headers = {
            key.lower(): value for key, value in diffusion_request.header_items()
        }
        self.assertEqual(headers["x-rapidapi-key"], "diffusion-secret")
        self.assertEqual(
            headers["x-rapidapi-host"],
            "try-on-diffusion.p.rapidapi.com",
        )

    def test_virtual_try_on4_posts_person_and_garment_images(self):
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if CATALOG_IMAGES_BY_URL.get(product.url)
        )
        result_image = _jpeg_fixture(420, 600)
        with patch(
            "web.servidor._download_catalog_image",
            return_value=_jpeg_fixture(320, 420),
        ), patch("web.servidor.RAPIDAPI_VTON4_KEY", "vton4-secret"), patch(
            "web.servidor.urlopen",
            return_value=_FakeResponse(
                result_image,
                {"Content-Type": "image/jpeg"},
            ),
        ) as requests:
            result = _try_on_vton4(_jpeg_fixture(), product)

        self.assertTrue(
            result["result_image_data_url"].startswith("data:image/jpeg;base64,")
        )
        api_request = requests.call_args[0][0]
        self.assertEqual(
            api_request.full_url,
            "https://virtual-try-on4.p.rapidapi.com/tryon",
        )
        self.assertIn(b'name="personImage"; filename="person.jpg"', api_request.data)
        self.assertIn(b'name="clothImage"; filename="cloth.jpg"', api_request.data)
        headers = {
            key.lower(): value for key, value in api_request.header_items()
        }
        self.assertEqual(headers["x-rapidapi-key"], "vton4-secret")
        self.assertEqual(
            headers["x-rapidapi-host"], "virtual-try-on4.p.rapidapi.com"
        )

    def test_clothing_try_on_api_posts_images_and_returns_binary_result(self):
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        person_image = _jpeg_fixture(420, 600)
        garment_image = _jpeg_fixture(320, 420)
        with patch(
            "web.servidor._download_catalog_image",
            return_value=garment_image,
        ), patch(
            "web.servidor.RAPIDAPI_CLOTHING_TRYON_KEY",
            "clothing-tryon-secret",
        ), patch(
            "web.servidor.urlopen",
            return_value=_FakeResponse(
                person_image,
                {"Content-Type": "image/jpeg"},
            ),
        ) as requests:
            result = _try_on_clothing_api(person_image, product)

        self.assertTrue(
            result["result_image_data_url"].startswith("data:image/jpeg;base64,")
        )
        api_request = requests.call_args[0][0]
        self.assertEqual(
            api_request.full_url,
            "https://clothing-try-on-api-see-how-clothes-look-on-a-person.p.rapidapi.com/v1/try-on/clothes",
        )
        self.assertIn(b'name="person_image"; filename="person.jpg"', api_request.data)
        self.assertIn(b'name="garment_image"; filename="garment.jpg"', api_request.data)
        self.assertIn(b'name="garment_type"\r\n\r\nupper', api_request.data)
        headers = {key.lower(): value for key, value in api_request.header_items()}
        self.assertEqual(headers["x-rapidapi-key"], "clothing-tryon-secret")
        self.assertEqual(
            headers["x-rapidapi-host"],
            "clothing-try-on-api-see-how-clothes-look-on-a-person.p.rapidapi.com",
        )

    def test_virtual_try_on_refines_primary_result_with_clothes_refiner(self):
        server = self.start_server()
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "upper_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        person_image = _jpeg_fixture()
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "product_url": product.url,
                    "provider": "refiner",
                    "gender": "man",
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        coarse_url = "https://images.example/coarse.jpg"
        refined_url = "https://images.example/refined.jpg"

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", "primary-secret"), \
                patch(
                    "web.servidor.RAPIDAPI_REFINER_KEY",
                    "refiner-secret",
                ), \
                patch(
                    "web.servidor._download_catalog_image",
                    return_value=_jpeg_fixture(320, 420),
                ) as downloads, \
                patch(
                    "web.servidor.urlopen",
                    side_effect=[
                        _FakeResponse(b'{"id":"user-123"}'),
                        _FakeResponse(
                            b'{"error_code":0,"task_id":"coarse-task"}'
                        ),
                        _FakeResponse(
                            json.dumps(
                                {
                                    "error_code": 0,
                                    "task_status": 2,
                                    "output": {"image_url": coarse_url},
                                }
                            ).encode("utf-8")
                        ),
                        _FakeResponse(
                            b'{"error_code":0,"task_id":"refiner-task"}'
                        ),
                        _FakeResponse(
                            json.dumps(
                                {
                                    "error_code": 0,
                                    "task_status": 2,
                                    "output": {"image_url": refined_url},
                                }
                            ).encode("utf-8")
                        ),
                    ],
                ) as requests, \
                patch("web.servidor.time.sleep"):
            with urlopen(request) as response:
                data = json.loads(response.read())

        self.assertEqual(data["status"], "success")
        self.assertEqual(
            data["detail"],
            "Resultado Probador (Try on Clothes Refiner)",
        )
        self.assertEqual(data["result_image_url"], refined_url)
        self.assertEqual(downloads.call_count, 2)
        self.assertEqual(requests.call_count, 5)
        primary_request = requests.call_args_list[1][0][0]
        refiner_request = requests.call_args_list[3][0][0]
        self.assertEqual(
            primary_request.full_url,
            "https://try-on-clothes-pro.p.rapidapi.com/"
            "portrait/editing/try-on-clothes-pro",
        )
        self.assertEqual(
            refiner_request.full_url,
            "https://try-on-clothes-refiner.p.rapidapi.com/"
            "portrait/enhance/try-on-clothes-refiner",
        )
        self.assertIn(b'name="coarse_image"; filename="coarse.jpg"', refiner_request.data)
        self.assertIn(b'name="person_image"; filename="person.jpg"', refiner_request.data)
        self.assertIn(b'name="top_garment"; filename="top-garment.jpg"', refiner_request.data)
        self.assertIn(b'name="gender"\r\n\r\nman', refiner_request.data)
        refiner_headers = {
            key.lower(): value for key, value in refiner_request.header_items()
        }
        self.assertEqual(refiner_headers["x-rapidapi-key"], "refiner-secret")
        self.assertEqual(
            refiner_headers["x-rapidapi-host"],
            "try-on-clothes-refiner.p.rapidapi.com",
        )

    def test_virtual_try_on_uses_photo_crop_for_bottom_garment_reference(self):
        server = self.start_server()
        product = next(
            product
            for product in CATALOG_PRODUCTS
            if _virtual_try_on_category(product) == "lower_body"
            and CATALOG_IMAGES_BY_URL.get(product.url)
        )
        person_image = _jpeg_fixture(600, 800)
        request = Request(
            f"http://127.0.0.1:{server.server_port}/api/try-on",
            data=json.dumps(
                {
                    "person_image_base64": base64.b64encode(
                        person_image
                    ).decode("ascii"),
                    "product_url": product.url,
                }
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer supabase-access-token",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        with patch("web.servidor.SUPABASE_URL", "https://supabase.example"), \
                patch("web.servidor.SUPABASE_PUBLISHABLE_KEY", "publishable-key"), \
                patch("web.servidor.RAPIDAPI_KEY", "rapidapi-secret"), \
                patch(
                    "web.servidor.urlopen",
                    side_effect=[
                        _FakeResponse(b'{"id":"user-123"}'),
                        _FakeResponse(person_image),
                        _FakeResponse(b'{"error_code":0,"task_id":"task-456"}'),
                        _FakeResponse(
                            b'{"error_code":0,"task_status":2,'
                            b'"output":{"image_url":"https://images.example/result.jpg"}}'
                        ),
                    ],
                ) as requests:
            with urlopen(request) as response:
                data = json.loads(response.read())

        self.assertEqual(data["status"], "success")
        self.assertEqual(requests.call_count, 4)
        rapidapi_request = requests.call_args_list[2][0][0]
        self.assertIn(
            b'name="person_image"; filename="person.jpg"',
            rapidapi_request.data,
        )
        self.assertIn(
            b'name="top_garment"; filename="top-garment.jpg"',
            rapidapi_request.data,
        )
        self.assertIn(
            b'name="bottom_garment"; filename="bottom-garment.jpg"',
            rapidapi_request.data,
        )
        self.assertEqual(
            requests.call_args_list[1][0][0].full_url,
            CATALOG_IMAGES_BY_URL[product.url],
        )


if __name__ == "__main__":
    unittest.main()
