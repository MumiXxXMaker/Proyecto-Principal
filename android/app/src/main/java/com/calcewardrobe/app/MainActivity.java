package com.calcewardrobe.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.Insets;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.content.res.ColorStateList;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.JsonReader;
import android.util.JsonToken;
import android.util.LruCache;
import android.text.Editable;
import android.text.TextWatcher;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.inputmethod.InputMethodManager;
import android.content.Context;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TableLayout;
import android.widget.TableRow;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.util.zip.GZIPInputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class MainActivity extends Activity {
    private static final int PHOTO_REQUEST = 41;
    private static final String PREFERENCES = "calce_native";
    private static final String API_VERSION = "1";
    private static final int CATALOG_PAGE_SIZE = 20;
    private static final int MAX_REMOTE_IMAGE_BYTES = 12 * 1024 * 1024;
    private static final String TAG = "Calce";
    private static final String HERO_PRODUCT_URL =
            "https://www.paris.cl/vestido-blanco-mujer-MKV9BF9277.html";
    private static final String OFFLINE_MESSAGE =
            "No hay conexión a internet. Conéctate a internet para continuar.";
    private static final int NAVY = Color.rgb(25, 56, 94);
    private static final int BACKGROUND = Color.rgb(244, 248, 252);
    private static final int INK = NAVY;
    private static final int MUTED = Color.rgb(111, 125, 143);
    private static final int LINE = Color.rgb(220, 230, 239);
    private static final int ACCENT = Color.rgb(74, 159, 201);
    private static final int ACCENT_DARK = Color.rgb(168, 45, 120);
    private static final int ACCENT_LIGHT = Color.rgb(234, 245, 251);

    private final ExecutorService ioExecutor = Executors.newFixedThreadPool(3);
    private final LruCache<String, Bitmap> imageCache = new LruCache<String, Bitmap>(
            Math.max(1024, (int) (Runtime.getRuntime().maxMemory() / 1024 / 8))
    ) {
        @Override
        protected int sizeOf(String key, Bitmap bitmap) {
            return Math.max(1, bitmap.getByteCount() / 1024);
        }
    };
    private final List<Product> products = new ArrayList<>();
    private final List<SizeRange> sizeRanges = new ArrayList<>();
    private LinearLayout content;
    private LinearLayout navigation;
    private ScrollView contentScroller;
    private TextView connectivityBanner;
    private String currentTab = "Home";
    private String searchText = "";
    private String selectedStore = "Todas";
    private String selectedSort = "Recomendados";
    private int catalogPage;
    private int catalogColumns = 2;
    private LinearLayout catalogResults;
    private TextView catalogSummary;
    private TextView catalogViewCount;
    private Future<?> catalogFilterTask;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private Runnable pendingCatalogFilter;
    private int catalogFilterGeneration;
    private Uri selectedPhotoUri;
    private Bitmap selectedPhoto;
    private String selectedProductUrl;
    private TextView tryOnStatus;
    private ImageView tryOnResultImage;
    private JSONObject serviceConfig;
    private String accessToken;
    private String accountEmail;
    private EditText bustInput;
    private EditText waistInput;
    private EditText hipInput;
    private TextView fitResult;
    private boolean accountCreateMode;
    private ConnectivityManager connectivityManager;
    private ConnectivityManager.NetworkCallback networkCallback;
    private Typeface appTypeface;
    private Bitmap brandLogo;
    private int safeInsetLeft;
    private int safeInsetRight;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(BACKGROUND);
        getWindow().setNavigationBarColor(Color.WHITE);
        getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
        );
        appTypeface = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? Typeface.createFromAsset(getAssets(), "fonts/montserrat-variable.ttf")
                : Typeface.create("sans-serif", Typeface.NORMAL);
        loadSavedState();
        loadBundledData();
        buildShell();
        renderTab(currentTab);
        loadSavedPhotoAsync();
        monitorConnectivity();
        loadServiceConfig();
        loadCatalog();
    }

    @Override
    protected void onDestroy() {
        if (connectivityManager != null && networkCallback != null) {
            connectivityManager.unregisterNetworkCallback(networkCallback);
        }
        cancelCatalogFiltering();
        ioExecutor.shutdownNow();
        imageCache.evictAll();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (!"Home".equals(currentTab)) {
            renderTab("Home");
            return;
        }
        super.onBackPressed();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != PHOTO_REQUEST || resultCode != RESULT_OK || data == null) {
            return;
        }
        Uri uri = data.getData();
        if (uri == null) {
            return;
        }
        try {
            getContentResolver().takePersistableUriPermission(
                    uri,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION
            );
        } catch (SecurityException ignored) {
            // Some document providers do not offer persistable permissions.
        }
        Uri previousUri = selectedPhotoUri;
        selectedPhotoUri = uri;
        ioExecutor.execute(() -> {
            try {
                Bitmap bitmap = decodePhoto(uri);
                if (bitmap == null) {
                    throw new IOException("No se pudo leer la imagen.");
                }
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed() || !uri.equals(selectedPhotoUri)) {
                        bitmap.recycle();
                        return;
                    }
                    selectedPhoto = bitmap;
                    saveSelectedPhoto(uri.toString());
                    if ("Tu Calce".equals(currentTab) || "Probador".equals(currentTab)) {
                        renderTab(currentTab);
                    }
                });
            } catch (IOException | SecurityException exception) {
                runOnUiThread(() -> {
                    if (uri.equals(selectedPhotoUri)) {
                        selectedPhotoUri = previousUri;
                    }
                    showMessage("No se pudo abrir la imagen: " + exception.getMessage());
                });
            }
        });
    }

    private void buildShell() {
        LinearLayout shell = new LinearLayout(this);
        shell.setOrientation(LinearLayout.VERTICAL);
        shell.setBackgroundColor(BACKGROUND);

        LinearLayout header = new LinearLayout(this);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(14), dp(10), dp(14), dp(10));
        header.setBackgroundColor(Color.WHITE);
        header.setOrientation(LinearLayout.HORIZONTAL);
        ImageView logo = new ImageView(this);
        logo.setImageBitmap(loadBrandLogo());
        logo.setScaleType(ImageView.ScaleType.FIT_CENTER);
        LinearLayout.LayoutParams logoParams = new LinearLayout.LayoutParams(dp(39), dp(43));
        logoParams.rightMargin = dp(9);
        header.addView(logo, logoParams);
        LinearLayout brand = new LinearLayout(this);
        brand.setOrientation(LinearLayout.VERTICAL);
        TextView brandName = text("Calce", 24, NAVY, true);
        brandName.setLetterSpacing(-0.045f);
        brand.addView(brandName);
        TextView brandTagline = text("PROBADOR ONLINE", 8, MUTED, true);
        brandTagline.setLetterSpacing(0.11f);
        brand.addView(brandTagline);
        header.addView(brand);
        shell.addView(header, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
        ));
        View headerDivider = new View(this);
        headerDivider.setBackgroundColor(LINE);
        shell.addView(headerDivider, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                dp(1)
        ));

        connectivityBanner = text(
                OFFLINE_MESSAGE,
                14,
                NAVY,
                true
        );
        connectivityBanner.setBackgroundColor(BACKGROUND);
        connectivityBanner.setPadding(dp(18), dp(10), dp(18), dp(10));
        connectivityBanner.setVisibility(View.GONE);
        connectivityBanner.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        shell.addView(connectivityBanner, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
        ));

        contentScroller = new ScrollView(this);
        contentScroller.setFillViewport(true);
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(18), dp(18), dp(18), dp(24));
        contentScroller.addView(content);
        shell.addView(contentScroller, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                0,
                1
        ));

        navigation = new LinearLayout(this);
        navigation.setGravity(Gravity.CENTER);
        navigation.setBackgroundColor(Color.WHITE);
        navigation.setElevation(dp(8));
        View navigationDivider = new View(this);
        navigationDivider.setBackgroundColor(LINE);
        shell.addView(navigationDivider, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                dp(1)
        ));
        shell.addView(navigation, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                dp(70)
        ));
        if (Build.VERSION.SDK_INT >= 35) {
            shell.setOnApplyWindowInsetsListener((view, insets) -> {
                Insets safeInsets = insets.getInsets(
                        WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout()
                );
                safeInsetLeft = safeInsets.left;
                safeInsetRight = safeInsets.right;
                header.setPadding(
                        dp(14) + safeInsets.left,
                        dp(10) + safeInsets.top,
                        dp(14) + safeInsets.right,
                        dp(10)
                );
                updateContentPadding();
                connectivityBanner.setPadding(
                        dp(18) + safeInsets.left,
                        dp(10),
                        dp(18) + safeInsets.right,
                        dp(10)
                );
                navigation.setPadding(
                        safeInsets.left,
                        0,
                        safeInsets.right,
                        safeInsets.bottom
                );
                ViewGroup.LayoutParams navigationParams = navigation.getLayoutParams();
                navigationParams.height = dp(70) + safeInsets.bottom;
                navigation.setLayoutParams(navigationParams);
                return insets;
            });
        }
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(BACKGROUND);
        root.addView(shell, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
        ));
        View splashScreen = createSplashScreen();
        root.addView(splashScreen, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
        ));
        setContentView(root);
        splashScreen.postDelayed(() -> root.removeView(splashScreen), 1000);
    }

    private View createSplashScreen() {
        LinearLayout splash = new LinearLayout(this);
        splash.setGravity(Gravity.CENTER);
        splash.setOrientation(LinearLayout.VERTICAL);
        splash.setBackgroundColor(Color.WHITE);
        splash.setClickable(true);

        ImageView logo = new ImageView(this);
        logo.setImageBitmap(loadBrandLogo());
        logo.setScaleType(ImageView.ScaleType.FIT_CENTER);
        logo.setContentDescription("Logotipo de Calce");
        splash.addView(logo, new LinearLayout.LayoutParams(dp(144), dp(144)));

        TextView name = text("Calce", 30, NAVY, true);
        name.setLetterSpacing(-0.045f);
        LinearLayout.LayoutParams nameParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
        );
        nameParams.topMargin = dp(12);
        splash.addView(name, nameParams);

        TextView tagline = text("PROBADOR ONLINE", 9, MUTED, true);
        tagline.setLetterSpacing(0.11f);
        LinearLayout.LayoutParams taglineParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
        );
        taglineParams.topMargin = dp(2);
        splash.addView(tagline, taglineParams);
        return splash;
    }

    private Bitmap loadBrandLogo() {
        if (brandLogo != null) {
            return brandLogo;
        }
        try (InputStream input = getAssets().open("images/calce-isotipo.png")) {
            brandLogo = BitmapFactory.decodeStream(input);
            if (brandLogo == null) {
                throw new IllegalStateException("No se pudo cargar el logotipo de Calce.");
            }
            return brandLogo;
        } catch (IOException exception) {
            throw new IllegalStateException("Falta el logotipo local de Calce.", exception);
        }
    }

    private void monitorConnectivity() {
        connectivityManager = (ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE);
        if (connectivityManager == null) {
            updateConnectivityBanner(false);
            return;
        }
        networkCallback = new ConnectivityManager.NetworkCallback() {
            @Override
            public void onAvailable(Network network) {
                updateConnectivityBanner(hasValidatedInternet(
                        connectivityManager.getNetworkCapabilities(network)
                ));
            }

            @Override
            public void onCapabilitiesChanged(
                    Network network,
                    NetworkCapabilities capabilities
            ) {
                updateConnectivityBanner(hasValidatedInternet(capabilities));
            }

            @Override
            public void onLost(Network network) {
                updateConnectivityBanner(hasValidatedInternet(
                        connectivityManager.getNetworkCapabilities(
                                connectivityManager.getActiveNetwork()
                        )
                ));
            }
        };
        connectivityManager.registerDefaultNetworkCallback(networkCallback);
        updateConnectivityBanner(hasValidatedInternet(
                connectivityManager.getNetworkCapabilities(connectivityManager.getActiveNetwork())
        ));
    }

    private boolean hasInternetConnection() {
        return connectivityManager != null && hasValidatedInternet(
                connectivityManager.getNetworkCapabilities(connectivityManager.getActiveNetwork())
        );
    }

    private static boolean hasValidatedInternet(NetworkCapabilities capabilities) {
        return capabilities != null
                && capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                && capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
    }

    private void updateConnectivityBanner(boolean connected) {
        runOnUiThread(() -> connectivityBanner.setVisibility(
                connected ? View.GONE : View.VISIBLE
        ));
    }

    private void renderTab(String tab) {
        cancelCatalogFiltering();
        currentTab = tab;
        content.removeAllViews();
        contentScroller.scrollTo(0, 0);
        content.setBackgroundColor(
                "Home".equals(tab) || "Catálogo".equals(tab) ? Color.WHITE : BACKGROUND
        );
        updateContentPadding();
        if ("Home".equals(tab)) {
            renderHome();
        } else if ("Catálogo".equals(tab)) {
            renderCatalog();
        } else if ("Tu Calce".equals(tab)) {
            renderCalce();
        } else if ("Probador".equals(tab)) {
            renderTryOn();
        } else if ("Info".equals(tab)) {
            renderInfo();
        } else {
            renderAccount();
        }
        renderNavigation();
    }

    private void cancelCatalogFiltering() {
        catalogFilterGeneration++;
        if (pendingCatalogFilter != null) {
            mainHandler.removeCallbacks(pendingCatalogFilter);
            pendingCatalogFilter = null;
        }
        if (catalogFilterTask != null) {
            catalogFilterTask.cancel(true);
            catalogFilterTask = null;
        }
    }

    private void renderNavigation() {
        navigation.removeAllViews();
        String[] tabs = {"Home", "Catálogo", "Tu Calce", "Probador", "Cuenta", "Info"};
        int[] icons = {
                R.drawable.nav_home,
                R.drawable.nav_catalog,
                R.drawable.nav_fit,
                R.drawable.nav_try_on,
                R.drawable.nav_account,
                R.drawable.nav_info
        };
        for (int index = 0; index < tabs.length; index++) {
            String tab = tabs[index];
            boolean selected = tab.equals(currentTab);
            LinearLayout item = new LinearLayout(this);
            item.setOrientation(LinearLayout.VERTICAL);
            item.setGravity(Gravity.CENTER);
            item.setPadding(dp(2), dp(5), dp(2), dp(4));
            item.setBackground(new RippleDrawable(
                    ColorStateList.valueOf(Color.argb(35, 168, 45, 120)),
                    roundedShape(
                            selected ? ACCENT_LIGHT : Color.TRANSPARENT,
                            Color.TRANSPARENT,
                            9
                    ),
                    roundedShape(Color.WHITE, Color.TRANSPARENT, 9)
            ));
            ImageView icon = new ImageView(this);
            icon.setImageResource(icons[index]);
            icon.setColorFilter(selected ? ACCENT_DARK : MUTED);
            item.addView(icon, new LinearLayout.LayoutParams(dp(20), dp(20)));
            TextView label = text(tab, 9, selected ? ACCENT_DARK : MUTED, true);
            label.setSingleLine(true);
            label.setGravity(Gravity.CENTER);
            LinearLayout.LayoutParams labelParams = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
            );
            labelParams.topMargin = dp(3);
            item.addView(label, labelParams);
            item.setClickable(true);
            item.setFocusable(true);
            item.setContentDescription(tab);
            item.setOnClickListener(view -> renderTab(tab));
            navigation.addView(item, new LinearLayout.LayoutParams(0, -1, 1));
        }
    }

    private void updateContentPadding() {
        int horizontal = "Home".equals(currentTab) ? 0 : dp(14);
        int top = "Home".equals(currentTab) ? 0 : dp(14);
        content.setPadding(
                horizontal + safeInsetLeft,
                top,
                horizontal + safeInsetRight,
                dp(24)
        );
    }

    private void renderHome() {
        FrameLayout hero = new FrameLayout(this);
        hero.setBackgroundColor(Color.rgb(232, 244, 250));
        ImageView heroImage = new ImageView(this);
        heroImage.setScaleType(ImageView.ScaleType.CENTER_CROP);
        Product heroProduct = findProduct(HERO_PRODUCT_URL);
        if (heroProduct != null) {
            loadImage(heroProduct.imageUrl, heroImage);
        }
        hero.addView(heroImage, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
        ));

        View imageFade = new View(this);
        imageFade.setBackground(new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{
                        Color.TRANSPARENT,
                        Color.argb(50, 244, 248, 252),
                        BACKGROUND
                }
        ));
        hero.addView(imageFade, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
        ));

        LinearLayout copy = new LinearLayout(this);
        copy.setOrientation(LinearLayout.VERTICAL);
        copy.setPadding(dp(20), 0, dp(20), 0);
        TextView eyebrow = text("CALCE · ESTILO PERSONAL", 11, ACCENT_DARK, true);
        eyebrow.setLetterSpacing(0.14f);
        copy.addView(eyebrow);
        TextView heading = text(
                "Tu estilo, tu calce, tu manera de elegir.",
                32,
                NAVY,
                true
        );
        heading.setLetterSpacing(-0.055f);
        heading.setLineSpacing(-dp(2), 1f);
        addTopMargin(copy, heading, 12);
        TextView intro = text(
                "Explora prendas, descubre nuevos favoritos y encuentra referencias "
                        + "que te ayuden a elegir con más confianza.",
                17,
                NAVY,
                false
        );
        intro.setLineSpacing(dp(7), 1f);
        addTopMargin(copy, intro, 12);
        FrameLayout.LayoutParams copyParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.BOTTOM
        );
        copyParams.bottomMargin = dp(126);
        hero.addView(copy, copyParams);

        Button explore = actionButton("Explorar prendas");
        explore.setTextSize(16);
        explore.setMinHeight(dp(56));
        explore.setBackground(new RippleDrawable(
                ColorStateList.valueOf(Color.argb(45, 168, 45, 120)),
                roundedShape(ACCENT, Color.TRANSPARENT, 14),
                roundedShape(Color.WHITE, Color.TRANSPARENT, 14)
        ));
        explore.setOnClickListener(view -> renderTab("Catálogo"));
        FrameLayout.LayoutParams exploreParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                dp(56),
                Gravity.BOTTOM
        );
        exploreParams.leftMargin = dp(14);
        exploreParams.rightMargin = dp(14);
        exploreParams.bottomMargin = dp(18);
        hero.addView(explore, exploreParams);
        int screenHeightDp = Math.round(
                getResources().getDisplayMetrics().heightPixels
                        / getResources().getDisplayMetrics().density
        );
        int heroHeight = Math.max(dp(390), Math.min(dp(500), dp(screenHeightDp - 150)));
        content.addView(hero, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                heroHeight
        ));

        LinearLayout howToWrap = new LinearLayout(this);
        howToWrap.setOrientation(LinearLayout.VERTICAL);
        howToWrap.setPadding(dp(14), dp(32), dp(14), 0);
        LinearLayout howTo = new LinearLayout(this);
        howTo.setOrientation(LinearLayout.VERTICAL);
        howTo.setPadding(dp(18), dp(22), dp(18), dp(22));
        howTo.setBackground(roundedShape(Color.WHITE, LINE, 20));
        TextView howToTitle = text("¿Qué es “Tu Calce” y cómo se usa?", 22, NAVY, true);
        howToTitle.setGravity(Gravity.CENTER);
        howToTitle.setLineSpacing(dp(2), 1f);
        howTo.addView(howToTitle);
        TextView howToIntro = text(
                "Tu Calce es una guía personal: usa una foto para orientar tu paleta de "
                        + "color y tus medidas corporales para estimar tallas y cómo podrían "
                        + "quedarte las prendas. Sus recomendaciones son referenciales.",
                14,
                MUTED,
                false
        );
        howToIntro.setGravity(Gravity.CENTER);
        howToIntro.setLineSpacing(dp(5), 1f);
        addTopMargin(howTo, howToIntro, 12);
        addHowToStep(howTo, "01", "Abre Tu Calce",
                "Entra desde el menú principal e inicia sesión si te lo solicita.");
        addHowToStep(howTo, "02", "Sube o toma una foto",
                "Elige una imagen con buena luz para recibir una orientación de color.");
        addHowToStep(howTo, "03", "Ingresa tus medidas",
                "Completa busto, cintura y cadera para estimar tallas.");
        addHowToStep(howTo, "04", "Revisa las sugerencias",
                "Compara paleta, medidas y prendas como referencias.");
        addHowToStep(howTo, "05", "Elige con confianza",
                "Confirma siempre los detalles y la disponibilidad en la tienda.");
        Button openFit = actionButton("Abrir Tu Calce");
        addTopMargin(howTo, openFit, 18);
        openFit.setOnClickListener(view -> renderTab("Tu Calce"));
        howToWrap.addView(howTo, matchWrap());
        content.addView(howToWrap, matchWrap());

        LinearLayout promiseWrap = new LinearLayout(this);
        promiseWrap.setOrientation(LinearLayout.VERTICAL);
        promiseWrap.setPadding(dp(14), dp(30), dp(14), dp(16));
        TextView promiseTitle = text(
                "Una experiencia para elegir a tu manera",
                22,
                NAVY,
                true
        );
        promiseTitle.setGravity(Gravity.CENTER);
        promiseWrap.addView(promiseTitle, matchWrap());
        String[][] promises = {
                {"Explora distintas tiendas", "Descubre prendas de Vestua, Paris y Tricot."},
                {"Encuentra tu estilo", "Navega por categorías y encuentra nuevas opciones."},
                {"Orientación de calce", "Compara referencias con tus medidas y preferencias."},
                {"Compra en origen", "Confirma disponibilidad directamente en la tienda."},
                {"Elige con confianza", "Usa la información como guía; tú decides qué te gusta."}
        };
        for (int index = 0; index < promises.length; index += 2) {
            LinearLayout row = new LinearLayout(this);
            row.setGravity(Gravity.TOP);
            addHomePromiseItem(row, promises[index][0], promises[index][1]);
            if (index + 1 < promises.length) {
                addHomePromiseItem(row, promises[index + 1][0], promises[index + 1][1]);
            }
            addTopMargin(promiseWrap, row, 12);
        }
        content.addView(promiseWrap, matchWrap());
    }

    private void addHomePromiseItem(LinearLayout row, String title, String detail) {
        LinearLayout item = new LinearLayout(this);
        item.setGravity(Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        item.setOrientation(LinearLayout.VERTICAL);
        item.setPadding(dp(6), dp(6), dp(6), dp(6));
        TextView titleView = text(title, 11, NAVY, true);
        titleView.setGravity(Gravity.CENTER);
        item.addView(titleView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
        ));
        TextView detailView = text(detail, 10, MUTED, false);
        detailView.setGravity(Gravity.CENTER);
        detailView.setLineSpacing(dp(2), 1f);
        addTopMargin(item, detailView, 5);
        row.addView(item, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
    }

    private void addHowToStep(
            LinearLayout parent,
            String number,
            String title,
            String description
    ) {
        LinearLayout step = new LinearLayout(this);
        step.setGravity(Gravity.CENTER_VERTICAL);
        step.setPadding(dp(12), dp(12), dp(12), dp(12));
        step.setBackground(roundedShape(Color.rgb(251, 252, 253), LINE, 12));
        TextView numberView = text(number, 11, Color.WHITE, true);
        numberView.setGravity(Gravity.CENTER);
        numberView.setBackground(roundedShape(ACCENT, Color.TRANSPARENT, 99));
        step.addView(numberView, new LinearLayout.LayoutParams(dp(30), dp(30)));
        LinearLayout copy = new LinearLayout(this);
        copy.setOrientation(LinearLayout.VERTICAL);
        TextView titleView = text(title, 14, NAVY, true);
        copy.addView(titleView);
        TextView detailView = text(description, 12, MUTED, false);
        detailView.setLineSpacing(dp(3), 1f);
        addTopMargin(copy, detailView, 5);
        LinearLayout.LayoutParams copyParams = new LinearLayout.LayoutParams(
                0,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                1
        );
        copyParams.leftMargin = dp(10);
        step.addView(copy, copyParams);
        addTopMargin(parent, step, 10);
    }

    private void renderInfo() {
        TextView eyebrow = text("CALCE · METODOLOGÍA", 11, ACCENT_DARK, true);
        eyebrow.setLetterSpacing(0.12f);
        content.addView(eyebrow, matchWrap());
        addText("Cómo comparamos las prendas", 30, NAVY, true);
        addText(
                "Conoce las medidas, rangos y criterios que usa Calce para ordenar las "
                        + "referencias. El resultado orienta tu elección y no garantiza el "
                        + "calce real.",
                13,
                MUTED,
                false
        );
        addInfoOverviewCard(
                "01",
                "Cintura y cadera",
                "Son las medidas corporales que se comparan para calcular el ajuste. "
                        + "El busto también se considera al estimar tallas."
        );
        addInfoOverviewCard(
                "02",
                "Holgura",
                "Se calcula restando la medida corporal a la medida de la prenda. "
                        + "Un valor positivo indica espacio; uno negativo, que mide menos."
        );
        addInfoOverviewCard(
                "03",
                "Menor puntaje",
                "Entre referencias comparables, un puntaje menor aparece primero. "
                        + "Con medidas incompletas, el diagnóstico es parcial."
        );

        LinearLayout sizeCard = card();
        sizeCard.addView(text("Tabla estándar de tallas", 18, NAVY, true));
        addTopMargin(sizeCard, text(
                "Rangos orientativos en centímetros. Las equivalencias pueden variar entre marcas.",
                12,
                MUTED,
                false
        ), 6);
        addTopMargin(sizeCard, text(
                "Desliza la tabla horizontalmente para ver todas las medidas.",
                11,
                MUTED,
                false
        ), 5);
        HorizontalScrollView tableScroller = new HorizontalScrollView(this);
        tableScroller.setHorizontalScrollBarEnabled(false);
        TableLayout table = new TableLayout(this);
        table.setBackgroundColor(Color.WHITE);
        TableRow header = new TableRow(this);
        String[] columnLabels = {
                "Talla alfa",
                "Talla EU",
                "Talla EE.UU.",
                "Busto / pecho",
                "Cintura",
                "Cadera"
        };
        int[] columnWidths = {dp(74), dp(72), dp(82), dp(106), dp(88), dp(88)};
        for (int index = 0; index < columnLabels.length; index++) {
            header.addView(sizeTableCell(
                    columnLabels[index],
                    columnWidths[index],
                    true
            ));
        }
        table.addView(header);
        for (SizeRange range : sizeRanges) {
            TableRow row = new TableRow(this);
            String[] values = {
                    range.label,
                    range.european,
                    range.us,
                    displayRange(range.bust),
                    displayRange(range.waist),
                    displayRange(range.hip)
            };
            for (int index = 0; index < values.length; index++) {
                row.addView(sizeTableCell(values[index], columnWidths[index], false));
            }
            table.addView(row);
            View divider = new View(this);
            divider.setBackgroundColor(LINE);
            table.addView(divider, new TableLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    dp(1)
            ));
        }
        tableScroller.addView(table, new HorizontalScrollView.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
        ));
        addTopMargin(sizeCard, tableScroller, 10);
        content.addView(sizeCard, matchWrap());

        LinearLayout easeCard = card();
        easeCard.addView(text("Rangos orientativos de holgura", 18, NAVY, true));
        addInfoRange(easeCard, "Ajustado", "0 a 4 cm", "Objetivo: 2 cm");
        addInfoRange(easeCard, "Regular", "2 a 8 cm", "Objetivo: 5 cm");
        addInfoRange(easeCard, "Holgado", "6 a 14 cm", "Objetivo: 10 cm");
        content.addView(easeCard, matchWrap());

        addCardAction(
                "Orientación de calce",
                "Las tallas y recomendaciones se estiman con tus medidas y son referenciales.",
                "Tu Calce"
        );
        addCardAction(
                "Catálogo independiente",
                "Los productos de esta versión están incluidos en la app; confirma stock y "
                        + "detalles directamente en la tienda.",
                "Catálogo"
        );
        addCardAction(
                "Servicios en línea",
                "El inicio de sesión y el probador virtual requieren conexión a internet.",
                "Cuenta"
        );
    }

    private void addInfoOverviewCard(String number, String title, String detail) {
        LinearLayout card = card();
        TextView numberView = text(number, 11, ACCENT_DARK, true);
        card.addView(numberView);
        addTopMargin(card, text(title, 18, NAVY, true), 7);
        addTopMargin(card, text(detail, 12, MUTED, false), 5);
        content.addView(card, matchWrap());
    }

    private TextView sizeTableCell(String value, int width, boolean heading) {
        TextView cell = text(value, 10, heading ? MUTED : NAVY, heading);
        cell.setPadding(dp(8), dp(11), dp(8), dp(11));
        cell.setBackgroundColor(heading ? ACCENT_LIGHT : Color.WHITE);
        cell.setMinWidth(width);
        return cell;
    }

    private static String displayRange(double[] range) {
        return Math.round(range[0]) + "–" + Math.round(range[1]);
    }

    private void addInfoRange(LinearLayout parent, String label, String range, String target) {
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        TextView name = text(label, 12, NAVY, true);
        row.addView(name, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        row.addView(text(range, 11, MUTED, false));
        TextView objective = text(target, 10, ACCENT_DARK, true);
        objective.setGravity(Gravity.RIGHT);
        LinearLayout.LayoutParams objectiveParams = new LinearLayout.LayoutParams(
                dp(94),
                ViewGroup.LayoutParams.WRAP_CONTENT
        );
        row.addView(objective, objectiveParams);
        addTopMargin(parent, row, 12);
    }

    private void addCardAction(String title, String detail, String destination) {
        LinearLayout card = card();
        card.addView(text(title, 18, NAVY, true));
        TextView subtitle = text(detail, 14, MUTED, false);
        addTopMargin(card, subtitle, 5);
        Button action = actionButton("Abrir");
        addTopMargin(card, action, 12);
        action.setOnClickListener(view -> renderTab(destination));
        content.addView(card, matchWrap());
    }

    private void renderCatalog() {
        catalogResults = null;
        addText("Catálogo", 32, NAVY, true);
        catalogSummary = text("", 12, MUTED, false);
        content.addView(catalogSummary, matchWrap());

        LinearLayout filters = card();
        LinearLayout filterRow = new LinearLayout(this);
        filterRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout storeColumn = new LinearLayout(this);
        storeColumn.setOrientation(LinearLayout.VERTICAL);
        storeColumn.addView(text("Filtrar por tienda", 10, MUTED, true));
        Spinner stores = new Spinner(this);
        stores.setBackground(roundedShape(Color.WHITE, LINE, 8));
        stores.setMinimumHeight(dp(42));
        ArrayAdapter<String> storeAdapter = new ArrayAdapter<>(
                this,
                android.R.layout.simple_spinner_item,
                new String[]{"Todas", "Vestua", "Paris", "Tricot"}
        );
        storeAdapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        stores.setAdapter(storeAdapter);
        stores.setSelection(storeAdapter.getPosition(selectedStore));
        addTopMargin(storeColumn, stores, 4);
        filterRow.addView(storeColumn, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        LinearLayout sortColumn = new LinearLayout(this);
        sortColumn.setOrientation(LinearLayout.VERTICAL);
        sortColumn.addView(text("Ordenar por", 10, MUTED, true));
        Spinner sort = new Spinner(this);
        sort.setBackground(roundedShape(Color.WHITE, LINE, 8));
        sort.setMinimumHeight(dp(42));
        ArrayAdapter<String> sortAdapter = new ArrayAdapter<>(
                this,
                android.R.layout.simple_spinner_item,
                new String[]{
                        "Recomendados",
                        "Precio: menor a mayor",
                        "Precio: mayor a menor",
                        "Nombre A-Z"
                }
        );
        sortAdapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        sort.setAdapter(sortAdapter);
        sort.setSelection(sortAdapter.getPosition(selectedSort));
        addTopMargin(sortColumn, sort, 4);
        LinearLayout.LayoutParams sortColumnParams = new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1);
        sortColumnParams.leftMargin = dp(8);
        filterRow.addView(sortColumn, sortColumnParams);
        filters.addView(filterRow, matchWrap());

        stores.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(
                    android.widget.AdapterView<?> parent,
                    View view,
                    int position,
                    long id
            ) {
                selectedStore = String.valueOf(parent.getItemAtPosition(position));
                catalogPage = 0;
                refreshCatalogResults();
            }

            @Override
            public void onNothingSelected(android.widget.AdapterView<?> parent) {}
        });
        sort.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(
                    android.widget.AdapterView<?> parent,
                    View view,
                    int position,
                    long id
            ) {
                selectedSort = String.valueOf(parent.getItemAtPosition(position));
                catalogPage = 0;
                refreshCatalogResults();
            }

            @Override
            public void onNothingSelected(android.widget.AdapterView<?> parent) {}
        });
        content.addView(filters, matchWrap());

        LinearLayout viewBar = new LinearLayout(this);
        viewBar.setGravity(Gravity.CENTER_VERTICAL);
        viewBar.setPadding(0, dp(6), 0, dp(6));
        catalogViewCount = text("", 11, MUTED, false);
        viewBar.addView(catalogViewCount, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        viewBar.addView(text("Vista", 10, MUTED, true));
        Button twoColumns = viewButton("2 columnas");
        LinearLayout.LayoutParams twoColumnsParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                dp(38)
        );
        twoColumnsParams.leftMargin = dp(6);
        viewBar.addView(twoColumns, twoColumnsParams);
        Button oneColumn = viewButton("1 columna");
        LinearLayout.LayoutParams oneColumnParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                dp(38)
        );
        oneColumnParams.leftMargin = dp(5);
        viewBar.addView(oneColumn, oneColumnParams);
        twoColumns.setOnClickListener(view -> {
            catalogColumns = 2;
            refreshCatalogResults();
            styleViewButton(twoColumns, catalogColumnCount() == 2);
            styleViewButton(oneColumn, catalogColumnCount() == 1);
        });
        oneColumn.setOnClickListener(view -> {
            catalogColumns = 1;
            refreshCatalogResults();
            styleViewButton(twoColumns, catalogColumnCount() == 2);
            styleViewButton(oneColumn, catalogColumnCount() == 1);
        });
        styleViewButton(twoColumns, catalogColumnCount() == 2);
        styleViewButton(oneColumn, catalogColumnCount() == 1);
        content.addView(viewBar, matchWrap());

        LinearLayout searchRow = new LinearLayout(this);
        searchRow.setGravity(Gravity.CENTER_VERTICAL);
        EditText search = editField("Buscar prendas");
        search.setText(searchText);
        search.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH);
        searchRow.addView(search, new LinearLayout.LayoutParams(0, dp(44), 1));
        Button searchAction = actionButton("Buscar");
        styleWebPrimaryButton(searchAction);
        LinearLayout.LayoutParams searchActionParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                dp(44)
        );
        searchActionParams.leftMargin = dp(6);
        searchRow.addView(searchAction, searchActionParams);
        searchAction.setOnClickListener(view -> hideKeyboard(search));
        search.setOnEditorActionListener((view, actionId, event) -> {
            hideKeyboard(search);
            return true;
        });
        search.addTextChangedListener(new TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence value, int start, int count, int after) {}

            @Override
            public void onTextChanged(CharSequence value, int start, int before, int count) {
                searchText = value.toString();
                catalogPage = 0;
                refreshCatalogResults();
            }

            @Override
            public void afterTextChanged(Editable value) {}
        });
        content.addView(searchRow, matchWrap());

        catalogResults = new LinearLayout(this);
        catalogResults.setOrientation(LinearLayout.VERTICAL);
        addTopMargin(content, catalogResults, 4);
        refreshCatalogResults();
    }

    private void refreshCatalogResults() {
        if (catalogResults == null) {
            return;
        }
        if (pendingCatalogFilter != null) {
            mainHandler.removeCallbacks(pendingCatalogFilter);
            pendingCatalogFilter = null;
        }
        if (catalogFilterTask != null) {
            catalogFilterTask.cancel(true);
            catalogFilterTask = null;
        }
        int requestId = ++catalogFilterGeneration;
        String query = searchText.trim().toLowerCase(Locale.ROOT);
        String store = selectedStore;
        String sort = selectedSort;
        int requestedPage = catalogPage;
        int columns = catalogColumnCount();
        catalogSummary.setText("Buscando prendas…");

        pendingCatalogFilter = () -> {
            pendingCatalogFilter = null;
            if (requestId != catalogFilterGeneration || isFinishing() || isDestroyed()) {
                return;
            }
            List<Product> snapshot = new ArrayList<>(products);
            catalogFilterTask = ioExecutor.submit(() -> {
                List<Product> matches = new ArrayList<>();
                for (int index = 0; index < snapshot.size(); index++) {
                    if ((index & 127) == 0 && Thread.currentThread().isInterrupted()) {
                        return;
                    }
                    Product product = snapshot.get(index);
                    if (!"Todas".equals(store) && !store.equals(product.store)) {
                        continue;
                    }
                    if (!query.isEmpty() && !product.searchable().contains(query)) {
                        continue;
                    }
                    matches.add(product);
                }
                if ("Precio: menor a mayor".equals(sort)) {
                    Collections.sort(matches, Comparator.comparingLong(
                            product -> product.price > 0 ? product.price : Long.MAX_VALUE
                    ));
                } else if ("Precio: mayor a menor".equals(sort)) {
                    Collections.sort(matches, (first, second) -> {
                        if (first.price <= 0) {
                            return second.price <= 0 ? 0 : 1;
                        }
                        if (second.price <= 0) {
                            return -1;
                        }
                        return Long.compare(second.price, first.price);
                    });
                } else if ("Nombre A-Z".equals(sort)) {
                    Collections.sort(matches, Comparator.comparing(
                            product -> product.normalizedTitle
                    ));
                }
                if (Thread.currentThread().isInterrupted()) {
                    return;
                }
                runOnUiThread(() -> {
                    if (requestId != catalogFilterGeneration || isFinishing() || isDestroyed()) {
                        return;
                    }
                    catalogFilterTask = null;
                    renderCatalogMatches(matches, requestedPage, columns);
                });
            });
        };
        mainHandler.postDelayed(pendingCatalogFilter, 120);
    }

    private void renderCatalogMatches(List<Product> matches, int requestedPage, int columns) {
        catalogResults.removeAllViews();
        int total = matches.size();
        int pageCount = Math.max(1, (total + CATALOG_PAGE_SIZE - 1) / CATALOG_PAGE_SIZE);
        catalogPage = Math.min(requestedPage, pageCount - 1);
        int start = catalogPage * CATALOG_PAGE_SIZE;
        int end = Math.min(start + CATALOG_PAGE_SIZE, total);
        catalogSummary.setText(total == 0
                ? (products.isEmpty() ? "Cargando las prendas incluidas en la app…" : "No se encontraron prendas.")
                : "Mostrando " + (start + 1) + "–" + end + " de " + total + " prendas");
        catalogViewCount.setText(total + " prendas");
        int cellWidth = Math.max(
                dp(140),
                (getResources().getDisplayMetrics().widthPixels
                        - dp(28)
                        - dp(14) * (columns - 1)) / columns
        );
        int imageHeight = Math.round(cellWidth * 1.25f);
        LinearLayout row = null;
        int shown = 0;
        for (int index = start; index < end; index++) {
            if (shown % columns == 0) {
                row = new LinearLayout(this);
                row.setGravity(Gravity.TOP);
                catalogResults.addView(row, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT
                ));
            }
            if (row != null) {
                addProductCard(row, matches.get(index), imageHeight, columns);
            }
            shown++;
        }
        if (shown == 0) {
            catalogResults.addView(text(
                    products.isEmpty() ? "El catálogo se está cargando." : "Prueba con otros filtros o palabras clave.",
                    14,
                    MUTED,
                    false
            ));
        }
        if (total > CATALOG_PAGE_SIZE) {
            LinearLayout pagination = new LinearLayout(this);
            pagination.setGravity(Gravity.CENTER);
            Button previous = secondaryButton("Anterior");
            previous.setEnabled(catalogPage > 0);
            previous.setAlpha(catalogPage > 0 ? 1f : .45f);
            previous.setOnClickListener(view -> {
                catalogPage--;
                refreshCatalogResults();
            });
            pagination.addView(previous, new LinearLayout.LayoutParams(
                    0,
                    dp(40),
                    1
            ));
            TextView pageLabel = text(
                    (catalogPage + 1) + " / " + pageCount,
                    11,
                    MUTED,
                    false
            );
            pageLabel.setGravity(Gravity.CENTER);
            pagination.addView(pageLabel, new LinearLayout.LayoutParams(
                    dp(70),
                    ViewGroup.LayoutParams.WRAP_CONTENT
            ));
            Button next = webPrimaryButton("Siguiente");
            next.setEnabled(catalogPage < pageCount - 1);
            next.setAlpha(catalogPage < pageCount - 1 ? 1f : .45f);
            next.setOnClickListener(view -> {
                catalogPage++;
                refreshCatalogResults();
            });
            LinearLayout.LayoutParams nextParams = new LinearLayout.LayoutParams(
                    0,
                    dp(40),
                    1
            );
            nextParams.leftMargin = dp(8);
            pagination.addView(next, nextParams);
            addTopMargin(catalogResults, pagination, 8);
        }
    }

    private int catalogColumnCount() {
        int screenWidthDp = Math.round(
                getResources().getDisplayMetrics().widthPixels
                        / getResources().getDisplayMetrics().density
        );
        return screenWidthDp <= 360 ? 1 : catalogColumns;
    }

    private Button viewButton(String label) {
        Button button = new Button(this);
        button.setAllCaps(false);
        button.setText(label);
        button.setTextSize(10);
        button.setTypeface(Typeface.create(appTypeface, Typeface.BOLD));
        button.setPadding(dp(7), 0, dp(7), 0);
        button.setMinHeight(dp(38));
        button.setBackgroundTintList(null);
        return button;
    }

    private void styleViewButton(Button button, boolean selected) {
        button.setTextColor(selected ? Color.rgb(22, 104, 183) : MUTED);
        button.setBackground(roundedShape(
                selected ? Color.rgb(234, 244, 253) : Color.WHITE,
                selected ? Color.rgb(195, 220, 241) : LINE,
                8
        ));
    }

    private void addProductCard(
            LinearLayout parent,
            Product product,
            int imageHeight,
            int columns
    ) {
        LinearLayout item = new LinearLayout(this);
        item.setOrientation(LinearLayout.VERTICAL);
        item.setBackground(roundedShape(Color.WHITE, LINE, 12));
        item.setClipToOutline(true);
        if (!product.imageUrl.isEmpty()) {
            FrameLayout imageFrame = new FrameLayout(this);
            imageFrame.setBackgroundColor(BACKGROUND);
            ImageView image = new ImageView(this);
            image.setScaleType(ImageView.ScaleType.CENTER_CROP);
            imageFrame.addView(image, new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT
            ));
            item.addView(imageFrame, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    imageHeight
            ));
            loadImage(product.imageUrl, image, imageHeight);
        }
        LinearLayout details = new LinearLayout(this);
        details.setOrientation(LinearLayout.VERTICAL);
        details.setPadding(dp(10), dp(10), dp(10), dp(10));
        String brand = product.brand.isEmpty() ? product.store : product.brand;
        TextView metadata = text(
                brand.toUpperCase(Locale.ROOT) + " · " + product.store,
                9,
                MUTED,
                true
        );
        details.addView(metadata);
        TextView title = text(product.title, 12, INK, true);
        title.setMaxLines(2);
        title.setEllipsize(android.text.TextUtils.TruncateAt.END);
        addTopMargin(details, title, 5);
        if (product.price > 0) {
            addTopMargin(details, text(formatPrice(product.price), 13, NAVY, true), 5);
        }
        item.addView(details, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
        ));
        LinearLayout actions = new LinearLayout(this);
        actions.setGravity(Gravity.CENTER_VERTICAL);
        Button open = actionButton("Ver tienda");
        styleWebPrimaryButton(open);
        open.setOnClickListener(view -> openProduct(product.url));
        open.setTextSize(10);
        actions.addView(open, new LinearLayout.LayoutParams(0, dp(38), 1));
        Button tryOn = actionButton("Probar");
        tryOn.setOnClickListener(view -> {
            selectedProductUrl = product.url;
            renderTab("Probador");
        });
        styleWebSecondaryButton(tryOn);
        tryOn.setTextSize(10);
        LinearLayout.LayoutParams second = new LinearLayout.LayoutParams(0, dp(38), 1);
        second.leftMargin = dp(8);
        actions.addView(tryOn, second);
        details.addView(actions);
        LinearLayout.LayoutParams itemParams = new LinearLayout.LayoutParams(
                0,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                1
        );
        if (parent.getChildCount() > 0) {
            itemParams.leftMargin = dp(7);
        } else if (columns > 1) {
            itemParams.rightMargin = dp(7);
        }
        itemParams.bottomMargin = dp(10);
        parent.addView(item, itemParams);
    }

    private void renderCalce() {
        addText("Tu Calce", 28, NAVY, true);
        addText(
                "Ingresa tus medidas en centímetros y obtén una orientación de talla con "
                        + "la tabla incorporada. La foto se analiza en el dispositivo.",
                14,
                MUTED,
                false
        );
        LinearLayout measurements = card();
        measurements.addView(text("Medidas corporales", 17, NAVY, true));
        bustInput = editField("Busto / pecho (cm)");
        waistInput = editField("Cintura (cm)");
        hipInput = editField("Cadera (cm)");
        bustInput.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
        waistInput.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
        hipInput.setInputType(android.text.InputType.TYPE_CLASS_NUMBER
                | android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
        bustInput.setText(getPreferences(0).getString("bust", ""));
        waistInput.setText(getPreferences(0).getString("waist", ""));
        hipInput.setText(getPreferences(0).getString("hip", ""));
        addTopMargin(measurements, bustInput, 8);
        addTopMargin(measurements, waistInput, 4);
        addTopMargin(measurements, hipInput, 4);

        Button calculate = actionButton("Calcular talla orientativa");
        addTopMargin(measurements, calculate, 10);
        fitResult = text("", 15, NAVY, true);
        addTopMargin(measurements, fitResult, 8);
        content.addView(measurements, matchWrap());
        calculate.setOnClickListener(view -> calculateSizes());
        if (!bustInput.getText().toString().isEmpty()
                || !waistInput.getText().toString().isEmpty()
                || !hipInput.getText().toString().isEmpty()) {
            calculateSizes();
        }

        LinearLayout colorAnalysis = card();
        colorAnalysis.addView(text("Análisis de color", 17, NAVY, true));
        addTopMargin(colorAnalysis, text(
                "El análisis se realiza en el dispositivo y no necesita conexión.",
                13,
                MUTED,
                false
        ), 5);
        Button choose = actionButton(selectedPhoto == null ? "Elegir foto" : "Cambiar foto");
        choose.setOnClickListener(view -> choosePhoto());
        addTopMargin(colorAnalysis, choose, 8);
        if (selectedPhoto != null) {
            ImageView preview = new ImageView(this);
            preview.setImageBitmap(selectedPhoto);
            preview.setScaleType(ImageView.ScaleType.CENTER_CROP);
            preview.setBackground(roundedShape(BACKGROUND, Color.TRANSPARENT, 9));
            preview.setClipToOutline(true);
            preview.setLayoutParams(new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    dp(220)
            ));
            addTopMargin(colorAnalysis, preview, 8);
            Button analyze = actionButton("Analizar tonos");
            addTopMargin(colorAnalysis, analyze, 8);
            analyze.setOnClickListener(view -> analyzeColor());
            String saved = getPreferences(0).getString("palette_summary", "");
            if (!saved.isEmpty()) {
                addTopMargin(colorAnalysis, text(saved, 14, MUTED, false), 8);
            }
        }
        addTopMargin(content, colorAnalysis, 10);
    }

    private void calculateSizes() {
        double bust = parseMeasure(bustInput.getText().toString());
        double waist = parseMeasure(waistInput.getText().toString());
        double hip = parseMeasure(hipInput.getText().toString());
        if (bust < 0 || waist < 0 || hip < 0) {
            fitResult.setText("Revisa las medidas: usa números positivos en centímetros.");
            return;
        }
        getPreferences(0).edit()
                .putString("bust", bustInput.getText().toString().trim())
                .putString("waist", waistInput.getText().toString().trim())
                .putString("hip", hipInput.getText().toString().trim())
                .apply();
        if (bust <= 0 && waist <= 0 && hip <= 0) {
            fitResult.setText("Ingresa al menos una medida válida.");
            return;
        }

        List<SizeRange> compatible = new ArrayList<>();
        for (SizeRange range : sizeRanges) {
            if (range.contains("busto", bust)
                    && range.contains("cintura", waist)
                    && range.contains("cadera", hip)) {
                compatible.add(range);
            }
        }
        if (!compatible.isEmpty()) {
            fitResult.setText("Tallas compatibles: " + joinSizes(compatible)
                    + ". La equivalencia varía según la marca.");
            return;
        }

        double bestDistance = Double.MAX_VALUE;
        List<SizeRange> closest = new ArrayList<>();
        for (SizeRange range : sizeRanges) {
            double distance = range.distance("busto", bust)
                    + range.distance("cintura", waist)
                    + range.distance("cadera", hip);
            if (distance + 0.0001 < bestDistance) {
                bestDistance = distance;
                closest.clear();
                closest.add(range);
            } else if (Math.abs(distance - bestDistance) < 0.0001) {
                closest.add(range);
            }
        }
        fitResult.setText("No hay una coincidencia exacta. Talla más cercana: "
                + joinSizes(closest) + ". Confirma la guía de la tienda.");
    }

    private void analyzeColor() {
        if (selectedPhoto == null) {
            showMessage("Elige una foto antes de analizar.");
            return;
        }
        Map<Integer, Integer> buckets = new LinkedHashMap<>();
        float sampleScale = Math.min(
                1f,
                Math.min(
                        220f / selectedPhoto.getWidth(),
                        220f / selectedPhoto.getHeight()
                )
        );
        Bitmap sample = Bitmap.createScaledBitmap(
                selectedPhoto,
                Math.max(1, Math.round(selectedPhoto.getWidth() * sampleScale)),
                Math.max(1, Math.round(selectedPhoto.getHeight() * sampleScale)),
                true
        );
        for (int y = 0; y < sample.getHeight(); y++) {
            for (int x = 0; x < sample.getWidth(); x++) {
                int color = sample.getPixel(x, y);
                if (Color.alpha(color) < 180) {
                    continue;
                }
                int r = Color.red(color);
                int g = Color.green(color);
                int b = Color.blue(color);
                double luminance = r * 0.299 + g * 0.587 + b * 0.114;
                if (luminance < 20 || luminance > 245) {
                    continue;
                }
                int qr = Math.round(r / 24f) * 24;
                int qg = Math.round(g / 24f) * 24;
                int qb = Math.round(b / 24f) * 24;
                int key = Color.rgb(clamp(qr), clamp(qg), clamp(qb));
                buckets.put(key, buckets.containsKey(key) ? buckets.get(key) + 1 : 1);
            }
        }
        sample.recycle();
        List<Map.Entry<Integer, Integer>> palette = new ArrayList<>(buckets.entrySet());
        Collections.sort(palette, (left, right) -> right.getValue() - left.getValue());
        if (palette.isEmpty()) {
            showMessage("No se pudo detectar una paleta clara. Prueba otra imagen.");
            return;
        }
        if (palette.size() > 5) {
            palette = palette.subList(0, 5);
        }
        double hueSum = 0;
        double lightnessSum = 0;
        StringBuilder colors = new StringBuilder("Colores principales: ");
        for (int index = 0; index < palette.size(); index++) {
            int color = palette.get(index).getKey();
            double[] hsl = rgbToHsl(Color.red(color), Color.green(color), Color.blue(color));
            hueSum += hsl[0];
            lightnessSum += hsl[2];
            if (index > 0) {
                colors.append(", ");
            }
            colors.append(String.format(Locale.ROOT, "#%02X%02X%02X", Color.red(color),
                    Color.green(color), Color.blue(color)));
        }
        double averageHue = hueSum / palette.size();
        double averageLightness = lightnessSum / palette.size();
        String undertone = averageHue >= 330 || averageHue < 30
                ? "cálido"
                : averageHue < 200 ? "neutro" : "frío";
        String depth = averageLightness < .32 ? "muy profundo"
                : averageLightness < .5 ? "profundo"
                : averageLightness < .68 ? "medio" : "claro";
        String summary = "Subtono " + undertone + " · profundidad " + depth
                + ". La iluminación, el fondo y la ropa pueden influir. " + colors;
        getPreferences(0).edit().putString("palette_summary", summary).apply();
        renderTab(currentTab);
        showMessage("Análisis orientativo listo.");
    }

    private void renderTryOn() {
        addText("Probador virtual", 28, NAVY, true);
        addText(
                "La generación de imágenes requiere internet, una cuenta y un proveedor "
                        + "de prueba virtual habilitado.",
                14,
                MUTED,
                false
        );
        if (accountEmail == null) {
            LinearLayout loginCard = card();
            loginCard.addView(text("Inicia sesión para continuar", 17, NAVY, true));
            Button account = actionButton("Abrir Mi cuenta");
            addTopMargin(loginCard, account, 8);
            account.setOnClickListener(view -> renderTab("Cuenta"));
            addTopMargin(content, loginCard, 14);
            return;
        }
        LinearLayout sessionCard = card();
        sessionCard.addView(text("Sesión activa", 15, NAVY, true));
        addTopMargin(sessionCard, text("Sesión: " + accountEmail, 13, MUTED, false), 5);
        addTopMargin(content, sessionCard, 8);
        Button choose = actionButton(selectedPhoto == null ? "Elegir foto personal" : "Cambiar foto personal");
        choose.setOnClickListener(view -> choosePhoto());
        addTopMargin(content, choose, 8);
        if (selectedPhoto != null) {
            ImageView photo = new ImageView(this);
            photo.setImageBitmap(selectedPhoto);
            photo.setScaleType(ImageView.ScaleType.CENTER_CROP);
            photo.setBackground(roundedShape(BACKGROUND, Color.TRANSPARENT, 9));
            photo.setClipToOutline(true);
            photo.setLayoutParams(new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    dp(200)
            ));
            addTopMargin(content, photo, 8);
        }
        Product selectedProduct = findProduct(selectedProductUrl);
        if (selectedProduct == null) {
            addTopMargin(content, text("Selecciona una prenda en Catálogo para probarla.", 14, MUTED, false), 12);
            Button browse = actionButton("Elegir prenda");
            browse.setOnClickListener(view -> renderTab("Catálogo"));
            addTopMargin(content, browse, 8);
        } else {
            LinearLayout productCard = card();
            productCard.addView(text("Prenda seleccionada", 13, MUTED, false));
            productCard.addView(text(selectedProduct.title, 16, NAVY, true));
            Button changeProduct = actionButton("Cambiar prenda");
            changeProduct.setOnClickListener(view -> renderTab("Catálogo"));
            addTopMargin(productCard, changeProduct, 8);
            addTopMargin(content, productCard, 12);
        }
        Button run = actionButton("Generar prueba virtual");
        addTopMargin(content, run, 12);
        run.setOnClickListener(view -> runTryOn(run));
        tryOnStatus = text("", 14, MUTED, false);
        addTopMargin(content, tryOnStatus, 8);
        tryOnResultImage = new ImageView(this);
        tryOnResultImage.setAdjustViewBounds(true);
        addTopMargin(content, tryOnResultImage, 8);
        if (selectedPhoto == null || selectedProduct == null) {
            run.setEnabled(false);
            run.setAlpha(.55f);
        }
    }

    private void runTryOn(Button button) {
        if (!hasInternetConnection()) {
            updateConnectivityBanner(false);
            tryOnStatus.setText(OFFLINE_MESSAGE);
            return;
        }
        if (selectedPhoto == null || selectedProductUrl == null || serviceConfig == null) {
            showMessage("Falta una foto, una prenda o la conexión al servicio.");
            return;
        }
        button.setEnabled(false);
        tryOnStatus.setText("Preparando la foto…");
        String productUrl = selectedProductUrl;
        ioExecutor.execute(() -> {
            try {
                byte[] imageBytes = encodePhoto(selectedPhoto);
                String encoded = Base64.encodeToString(imageBytes, Base64.NO_WRAP);
                runOnUiThread(() -> tryOnStatus.setText("Generando la prueba virtual…"));
                JSONObject result = NativeApi.requestTryOn(
                        serviceConfig,
                        accessToken,
                        encoded,
                        productUrl
                );
                String imageUrl = result.optString("result_image_url", "");
                String imageDataUrl = result.optString("result_image_data_url", "");
                runOnUiThread(() -> {
                    button.setEnabled(true);
                    tryOnStatus.setText(result.optString("detail", "Prueba virtual completada."));
                    if (!imageUrl.isEmpty()) {
                        loadImage(imageUrl, tryOnResultImage);
                    } else if (imageDataUrl.matches(
                            "^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}$"
                    )) {
                        byte[] image = Base64.decode(
                                imageDataUrl.substring(imageDataUrl.indexOf(',') + 1),
                                Base64.DEFAULT
                        );
                        tryOnResultImage.setImageBitmap(
                                BitmapFactory.decodeByteArray(image, 0, image.length)
                        );
                    } else {
                        tryOnStatus.append("\nEl proveedor no devolvió una imagen válida.");
                    }
                });
            } catch (Exception exception) {
                runOnUiThread(() -> {
                    button.setEnabled(true);
                    tryOnStatus.setText("No se pudo completar la prueba: " + exception.getMessage());
                });
            }
        });
    }

    private void renderAccount() {
        if (accountEmail != null) {
            addText("Mi cuenta", 28, NAVY, true);
            LinearLayout accountCard = card();
            accountCard.addView(text("Sesión iniciada", 17, NAVY, true));
            addTopMargin(accountCard, text(accountEmail, 14, MUTED, false), 6);
            Button signOut = actionButton("Cerrar sesión");
            addTopMargin(accountCard, signOut, 12);
            content.addView(accountCard, matchWrap());
            signOut.setOnClickListener(view -> {
                getPreferences(0).edit().remove("access_token").remove("account_email").apply();
                accessToken = null;
                accountEmail = null;
                accountCreateMode = false;
                renderTab("Cuenta");
            });
            return;
        }
        LinearLayout loginCard = card();
        LinearLayout authBrand = new LinearLayout(this);
        authBrand.setGravity(Gravity.CENTER);
        ImageView logo = new ImageView(this);
        logo.setImageBitmap(loadBrandLogo());
        logo.setScaleType(ImageView.ScaleType.FIT_CENTER);
        authBrand.addView(logo, new LinearLayout.LayoutParams(dp(52), dp(56)));
        LinearLayout brandCopy = new LinearLayout(this);
        brandCopy.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams brandCopyParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
        );
        brandCopyParams.leftMargin = dp(8);
        authBrand.addView(brandCopy, brandCopyParams);
        brandCopy.addView(text("calce", 25, NAVY, true));
        TextView tagline = text("PROBADOR ONLINE", 8, MUTED, true);
        tagline.setLetterSpacing(0.11f);
        brandCopy.addView(tagline);
        addTopMargin(loginCard, authBrand, 2);

        LinearLayout modeTabs = new LinearLayout(this);
        modeTabs.setPadding(dp(4), dp(4), dp(4), dp(4));
        modeTabs.setBackground(roundedShape(Color.rgb(245, 243, 237), LINE, 10));
        Button signInTab = accountModeButton("Iniciar sesión", !accountCreateMode);
        Button signUpTab = accountModeButton("Crear cuenta", accountCreateMode);
        modeTabs.addView(signInTab, new LinearLayout.LayoutParams(0, dp(40), 1));
        modeTabs.addView(signUpTab, new LinearLayout.LayoutParams(0, dp(40), 1));
        addTopMargin(loginCard, modeTabs, 14);
        signInTab.setOnClickListener(view -> {
            if (accountCreateMode) {
                accountCreateMode = false;
                renderTab("Cuenta");
            }
        });
        signUpTab.setOnClickListener(view -> {
            if (!accountCreateMode) {
                accountCreateMode = true;
                renderTab("Cuenta");
            }
        });

        addTopMargin(loginCard, text("Correo electrónico", 12, MUTED, true), 14);
        EditText email = editField("tu@correo.com");
        email.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
        email.setTextSize(13);
        addTopMargin(loginCard, email, 6);
        addTopMargin(loginCard, text("Contraseña", 12, MUTED, true), 12);
        EditText password = editField("Mínimo 8 caracteres");
        password.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        password.setTextSize(13);
        addTopMargin(loginCard, password, 6);
        Button submit = webPrimaryButton(accountCreateMode ? "Crear cuenta" : "Iniciar sesión");
        submit.setMinHeight(dp(48));
        addTopMargin(loginCard, submit, 14);
        TextView status = text("", 14, MUTED, false);
        status.setLineSpacing(dp(3), 1f);
        status.setGravity(Gravity.CENTER);
        addTopMargin(loginCard, status, 14);
        status.setText(accountCreateMode
                ? "Crea una cuenta para sincronizar tus medidas y paleta."
                : "Inicia sesión para sincronizar de forma privada tus medidas y paleta.");
        submit.setOnClickListener(view ->
                authenticate(email, password, status, accountCreateMode));
        if (serviceConfig == null) {
            status.setText("Conectando con el servicio de cuentas…");
        }
        content.addView(loginCard, matchWrap());
    }

    private Button accountModeButton(String label, boolean selected) {
        Button button = new Button(this);
        button.setAllCaps(false);
        button.setText(label);
        button.setTextSize(11);
        button.setTypeface(Typeface.create(appTypeface, Typeface.BOLD));
        button.setTextColor(NAVY);
        button.setMinHeight(dp(40));
        button.setBackgroundTintList(null);
        button.setBackground(roundedShape(
                selected ? Color.WHITE : Color.TRANSPARENT,
                selected ? LINE : Color.TRANSPARENT,
                7
        ));
        return button;
    }

    private void authenticate(EditText emailField, EditText passwordField, TextView status, boolean signUp) {
        if (!hasInternetConnection()) {
            updateConnectivityBanner(false);
            status.setText(OFFLINE_MESSAGE);
            return;
        }
        String email = emailField.getText().toString().trim();
        String password = passwordField.getText().toString();
        if (email.isEmpty() || password.isEmpty()) {
            status.setText("Ingresa correo y contraseña.");
            return;
        }
        if (serviceConfig == null || serviceConfig.optString("supabase_publishable_key").isEmpty()) {
            status.setText("El servicio de cuentas no está configurado o no está disponible.");
            return;
        }
        status.setText(signUp ? "Creando cuenta…" : "Iniciando sesión…");
        ioExecutor.execute(() -> {
            try {
                JSONObject response = signUp
                        ? NativeApi.signUp(serviceConfig, email, password)
                        : NativeApi.signIn(serviceConfig, email, password);
                JSONObject user = response.optJSONObject("user");
                String token = response.optString("access_token", "");
                if (token.isEmpty()) {
                    runOnUiThread(() -> status.setText(
                            signUp
                                    ? "Revisa tu correo para confirmar la cuenta y luego inicia sesión."
                                    : "No se recibió una sesión válida."
                    ));
                    return;
                }
                String resolvedEmail = user == null ? email : user.optString("email", email);
                getPreferences(0).edit()
                        .putString("access_token", token)
                        .putString("account_email", resolvedEmail)
                        .apply();
                runOnUiThread(() -> {
                    accessToken = token;
                    accountEmail = resolvedEmail;
                    accountCreateMode = false;
                    hideKeyboard(emailField);
                    renderTab("Cuenta");
                });
            } catch (Exception exception) {
                runOnUiThread(() -> status.setText(
                        (signUp ? "No se pudo crear la cuenta: " : "No se pudo iniciar sesión: ")
                                + exception.getMessage()
                ));
            }
        });
    }

    private void choosePhoto() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("image/*");
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try {
            startActivityForResult(intent, PHOTO_REQUEST);
        } catch (android.content.ActivityNotFoundException exception) {
            showMessage("No hay una aplicación para elegir imágenes.");
        }
    }

    private void loadServiceConfig() {
        ioExecutor.execute(() -> {
            try {
                JSONObject config = NativeApi.loadConfig();
                if (!API_VERSION.equals(config.optString("api_version"))) {
                    throw new IOException("La versión del servicio no es compatible.");
                }
                serviceConfig = config;
                runOnUiThread(() -> {
                    if ("Cuenta".equals(currentTab)) {
                        renderTab(currentTab);
                    }
                });
            } catch (Exception exception) {
                runOnUiThread(() -> {
                    if ("Cuenta".equals(currentTab)) {
                        renderTab(currentTab);
                        addTopMargin(content, text(
                                "El servicio de cuentas no está disponible: " + exception.getMessage(),
                                13,
                                MUTED,
                                false
                        ), 8);
                    }
                });
            }
        });
    }

    private void loadCatalog() {
        ioExecutor.execute(() -> {
            List<Product> loaded = new ArrayList<>();
            try {
                readProducts("catalog_womenswear.json.gz", loaded, false);
                readProducts("catalog_vestua.json", loaded, true);
                Collections.sort(loaded, Comparator.comparing(
                        item -> item.normalizedTitle
                ));
            } catch (Exception exception) {
                runOnUiThread(() -> showMessage("No se pudo cargar el catálogo incluido: "
                        + exception.getMessage()));
                return;
            }
            runOnUiThread(() -> {
                products.clear();
                products.addAll(loaded);
                if ("Catálogo".equals(currentTab)) {
                    catalogResults = null;
                    renderTab(currentTab);
                }
            });
        });
    }

    private void loadBundledData() {
        try (InputStream input = getAssets().open("standard_sizes.json")) {
            JSONArray values = new JSONArray(readText(input));
            for (int index = 0; index < values.length(); index++) {
                JSONObject value = values.getJSONObject(index);
                sizeRanges.add(new SizeRange(
                        value.optString("etiqueta"),
                        value.optString("europea"),
                        value.optString("estadounidense"),
                        parseRange(value.optString("busto")),
                        parseRange(value.optString("cintura")),
                        parseRange(value.optString("cadera"))
                ));
            }
        } catch (IOException | JSONException exception) {
            showMessage("No se pudo cargar la tabla de tallas: " + exception.getMessage());
        }
    }

    private void readProducts(String assetName, List<Product> target, boolean vestua)
            throws IOException {
        try (InputStream asset = getAssets().open(assetName)) {
            InputStream input = assetName.endsWith(".gz")
                    ? new GZIPInputStream(asset)
                    : asset;
            try (JsonReader reader = new JsonReader(
                    new InputStreamReader(input, StandardCharsets.UTF_8)
            )) {
                reader.beginObject();
                boolean foundProducts = false;
                while (reader.hasNext()) {
                    if ("products".equals(reader.nextName())) {
                        foundProducts = true;
                        reader.beginArray();
                        while (reader.hasNext()) {
                            target.add(readProduct(reader, vestua));
                        }
                        reader.endArray();
                    } else {
                        reader.skipValue();
                    }
                }
                reader.endObject();
                if (!foundProducts) {
                    throw new IOException("El archivo " + assetName + " no contiene productos.");
                }
            }
        }
    }

    private Product readProduct(JsonReader reader, boolean vestua) throws IOException {
        String title = "";
        String store = "";
        String brand = "";
        String type = null;
        String category = "";
        String url = "";
        String imageUrl = "";
        long price = 0;
        reader.beginObject();
        while (reader.hasNext()) {
            String name = reader.nextName();
            switch (name) {
                case "title":
                    title = readJsonString(reader);
                    break;
                case "store":
                    store = readJsonString(reader);
                    break;
                case "brand":
                    brand = readJsonString(reader);
                    break;
                case "type":
                    if (reader.peek() == JsonToken.NULL) {
                        reader.nextNull();
                        type = null;
                    } else {
                        type = readJsonString(reader);
                    }
                    break;
                case "catalog_categories":
                    category = readJsonString(reader);
                    break;
                case "url":
                    url = readJsonString(reader);
                    break;
                case "image_url":
                    imageUrl = readJsonString(reader);
                    break;
                case "price_clp":
                    price = readJsonPrice(reader);
                    break;
                default:
                    reader.skipValue();
            }
        }
        reader.endObject();
        return new Product(
                title,
                vestua ? "Vestua" : store,
                brand,
                type == null ? category : type,
                url,
                imageUrl,
                price
        );
    }

    private static String readJsonString(JsonReader reader) throws IOException {
        if (reader.peek() == JsonToken.NULL) {
            reader.nextNull();
            return "";
        }
        JsonToken token = reader.peek();
        if (token != JsonToken.STRING && token != JsonToken.NUMBER) {
            reader.skipValue();
            return "";
        }
        return reader.nextString();
    }

    private static long readJsonPrice(JsonReader reader) throws IOException {
        JsonToken token = reader.peek();
        if (token == JsonToken.NULL) {
            reader.nextNull();
            return 0;
        }
        if (token != JsonToken.NUMBER && token != JsonToken.STRING) {
            reader.skipValue();
            return 0;
        }
        try {
            return Long.parseLong(reader.nextString());
        } catch (NumberFormatException exception) {
            return 0;
        }
    }

    private Bitmap decodePhoto(Uri uri) throws IOException {
        BitmapFactory.Options bounds = new BitmapFactory.Options();
        bounds.inJustDecodeBounds = true;
        try (InputStream input = getContentResolver().openInputStream(uri)) {
            if (input == null) {
                throw new IOException("No se pudo abrir el archivo.");
            }
            BitmapFactory.decodeStream(input, null, bounds);
        }
        int sample = 1;
        while (bounds.outWidth / sample > 1200 || bounds.outHeight / sample > 1200) {
            sample *= 2;
        }
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inSampleSize = sample;
        try (InputStream input = getContentResolver().openInputStream(uri)) {
            if (input == null) {
                throw new IOException("No se pudo abrir el archivo.");
            }
            return BitmapFactory.decodeStream(input, null, options);
        }
    }

    private byte[] encodePhoto(Bitmap original) throws IOException {
        int maxSide = 1200;
        float scale = Math.min(1f, (float) maxSide
                / Math.max(original.getWidth(), original.getHeight()));
        int width = Math.max(1, Math.round(original.getWidth() * scale));
        int height = Math.max(1, Math.round(original.getHeight() * scale));
        Bitmap resized = Bitmap.createScaledBitmap(original, width, height, true);
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        resized.compress(Bitmap.CompressFormat.JPEG, 82, output);
        if (resized != original) {
            resized.recycle();
        }
        byte[] bytes = output.toByteArray();
        if (bytes.length > 5 * 1024 * 1024) {
            throw new IOException("La foto supera el tamaño permitido.");
        }
        return bytes;
    }

    private void loadImage(String url, ImageView target) {
        int maxSide = Math.max(
                getResources().getDisplayMetrics().widthPixels,
                dp(500)
        );
        loadImage(url, target, maxSide);
    }

    private void loadImage(String url, ImageView target, int maxSide) {
        if (!url.startsWith("https://")) {
            return;
        }
        target.setTag(url);
        Bitmap cached = imageCache.get(url);
        if (cached != null) {
            target.setImageBitmap(cached);
            target.setVisibility(View.VISIBLE);
            return;
        }
        ioExecutor.execute(() -> {
            java.net.HttpURLConnection connection = null;
            try {
                connection = (java.net.HttpURLConnection)
                        new java.net.URL(url).openConnection();
                connection.setConnectTimeout(10000);
                connection.setReadTimeout(15000);
                connection.setInstanceFollowRedirects(true);
                long contentLength = connection.getContentLengthLong();
                if (contentLength > MAX_REMOTE_IMAGE_BYTES) {
                    throw new IOException("La imagen remota supera el tamaño permitido.");
                }
                ByteArrayOutputStream downloaded = new ByteArrayOutputStream(
                        contentLength > 0 ? (int) contentLength : 8192
                );
                try (InputStream input = connection.getInputStream()) {
                    byte[] buffer = new byte[8192];
                    int count;
                    int total = 0;
                    while ((count = input.read(buffer)) != -1) {
                        total += count;
                        if (total > MAX_REMOTE_IMAGE_BYTES) {
                            throw new IOException("La imagen remota supera el tamaño permitido.");
                        }
                        downloaded.write(buffer, 0, count);
                    }
                }
                byte[] bytes = downloaded.toByteArray();
                BitmapFactory.Options bounds = new BitmapFactory.Options();
                bounds.inJustDecodeBounds = true;
                BitmapFactory.decodeByteArray(bytes, 0, bytes.length, bounds);
                if (bounds.outWidth <= 0 || bounds.outHeight <= 0) {
                    throw new IOException("El recurso remoto no es una imagen compatible.");
                }
                int sampleSize = 1;
                int requestedSide = Math.max(1, maxSide);
                while (bounds.outWidth / sampleSize > requestedSide
                        || bounds.outHeight / sampleSize > requestedSide) {
                    sampleSize *= 2;
                }
                BitmapFactory.Options options = new BitmapFactory.Options();
                options.inSampleSize = sampleSize;
                Bitmap bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.length, options);
                if (bitmap == null) {
                    throw new IOException("No se pudo decodificar la imagen remota.");
                }
                imageCache.put(url, bitmap);
                runOnUiThread(() -> {
                    if (url.equals(target.getTag())) {
                        target.setImageBitmap(bitmap);
                        target.setVisibility(View.VISIBLE);
                    }
                });
            } catch (IOException exception) {
                android.util.Log.w(TAG, "No se pudo cargar una imagen remota.", exception);
                runOnUiThread(() -> {
                    if (url.equals(target.getTag())) {
                        target.setVisibility(View.GONE);
                    }
                });
            } finally {
                if (connection != null) {
                    connection.disconnect();
                }
            }
        });
    }

    private Product findProduct(String url) {
        if (url == null) {
            return null;
        }
        for (Product product : products) {
            if (url.equals(product.url)) {
                return product;
            }
        }
        return null;
    }

    private void openProduct(String productUrl) {
        Uri uri = Uri.parse(productUrl);
        if (!"https".equals(uri.getScheme())) {
            showMessage("El enlace de la tienda no es seguro.");
            return;
        }
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (android.content.ActivityNotFoundException exception) {
            showMessage("No hay una aplicación para abrir el enlace.");
        }
    }

    private void saveSelectedPhoto(String value) {
        getPreferences(0).edit().putString("photo_uri", value).apply();
    }

    private void loadSavedState() {
        android.content.SharedPreferences preferences = getPreferences(0);
        accessToken = preferences.getString("access_token", null);
        accountEmail = preferences.getString("account_email", null);
        String savedUri = preferences.getString("photo_uri", null);
        if (savedUri != null) {
            selectedPhotoUri = Uri.parse(savedUri);
        }
    }

    private void loadSavedPhotoAsync() {
        Uri savedUri = selectedPhotoUri;
        if (savedUri == null) {
            return;
        }
        ioExecutor.execute(() -> {
            try {
                Bitmap bitmap = decodePhoto(savedUri);
                if (bitmap == null) {
                    throw new IOException("No se pudo leer la foto guardada.");
                }
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed() || !savedUri.equals(selectedPhotoUri)) {
                        bitmap.recycle();
                        return;
                    }
                    selectedPhoto = bitmap;
                    if ("Tu Calce".equals(currentTab) || "Probador".equals(currentTab)) {
                        renderTab(currentTab);
                    }
                });
            } catch (IOException | SecurityException exception) {
                android.util.Log.w(TAG, "No se pudo restaurar la foto guardada.", exception);
                runOnUiThread(() -> {
                    if (savedUri.equals(selectedPhotoUri)) {
                        selectedPhotoUri = null;
                        getPreferences(0).edit().remove("photo_uri").apply();
                        showMessage("No se pudo restaurar la foto guardada.");
                    }
                });
            }
        });
    }

    private void hideKeyboard(View view) {
        InputMethodManager manager = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
        if (manager != null) {
            manager.hideSoftInputFromWindow(view.getWindowToken(), 0);
        }
    }

    private void showMessage(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    private LinearLayout card() {
        LinearLayout view = new LinearLayout(this);
        view.setOrientation(LinearLayout.VERTICAL);
        view.setPadding(dp(14), dp(14), dp(14), dp(14));
        view.setBackground(roundedShape(Color.WHITE, LINE, 13));
        view.setElevation(dp(2));
        return view;
    }

    private EditText editField(String hint) {
        EditText field = new EditText(this);
        field.setSingleLine(true);
        field.setTextSize(15);
        field.setTextColor(NAVY);
        field.setHint(hint);
        field.setHintTextColor(MUTED);
        field.setPadding(dp(12), dp(8), dp(12), dp(8));
        field.setBackground(roundedShape(Color.WHITE, LINE, 9));
        return field;
    }

    private Button actionButton(String label) {
        Button button = new Button(this);
        button.setAllCaps(false);
        button.setText(label);
        button.setTextColor(Color.WHITE);
        button.setTextSize(12);
        button.setTypeface(Typeface.create(appTypeface, Typeface.BOLD));
        button.setMinHeight(dp(44));
        button.setPadding(dp(14), dp(6), dp(14), dp(6));
        button.setBackgroundTintList(null);
        button.setBackground(new RippleDrawable(
                ColorStateList.valueOf(Color.argb(45, 168, 45, 120)),
                roundedShape(ACCENT, Color.TRANSPARENT, 9),
                roundedShape(Color.WHITE, Color.TRANSPARENT, 9)
        ));
        return button;
    }

    private Button webPrimaryButton(String label) {
        Button button = actionButton(label);
        styleWebPrimaryButton(button);
        return button;
    }

    private Button secondaryButton(String label) {
        Button button = actionButton(label);
        styleWebSecondaryButton(button);
        return button;
    }

    private void styleWebPrimaryButton(Button button) {
        button.setTextColor(Color.WHITE);
        button.setBackgroundTintList(null);
        button.setBackground(new RippleDrawable(
                ColorStateList.valueOf(Color.argb(42, 25, 56, 94)),
                roundedShape(ACCENT, Color.TRANSPARENT, 8),
                roundedShape(Color.WHITE, Color.TRANSPARENT, 8)
        ));
    }

    private void styleWebSecondaryButton(Button button) {
        button.setTextColor(NAVY);
        button.setBackgroundTintList(null);
        button.setBackground(new RippleDrawable(
                ColorStateList.valueOf(Color.argb(30, 74, 159, 201)),
                roundedShape(Color.WHITE, LINE, 8),
                roundedShape(Color.WHITE, Color.TRANSPARENT, 8)
        ));
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setTypeface(Typeface.create(
                appTypeface,
                bold ? Typeface.BOLD : Typeface.NORMAL
        ));
        return view;
    }

    private GradientDrawable roundedShape(int fillColor, int strokeColor, int radiusDp) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fillColor);
        shape.setCornerRadius(dp(radiusDp));
        if (strokeColor != Color.TRANSPARENT) {
            shape.setStroke(dp(1), strokeColor);
        }
        return shape;
    }

    private void addText(String value, int size, int color, boolean bold) {
        TextView view = text(value, size, color, bold);
        content.addView(view, matchWrap());
        view.setPadding(0, 0, 0, dp(6));
    }

    private void addGap(int height) {
        View gap = new View(this);
        content.addView(gap, new LinearLayout.LayoutParams(1, dp(height)));
    }

    private void addTopMargin(ViewGroup parent, View child, int margin) {
        parent.addView(child, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
        ));
        ViewGroup.LayoutParams raw = child.getLayoutParams();
        if (raw instanceof LinearLayout.LayoutParams) {
            ((LinearLayout.LayoutParams) raw).topMargin = dp(margin);
            child.setLayoutParams(raw);
        }
    }

    private LinearLayout.LayoutParams matchWrap() {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
        );
        params.bottomMargin = dp(10);
        return params;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private static String readText(InputStream input) throws IOException {
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        int count;
        while ((count = input.read(buffer)) != -1) {
            output.write(buffer, 0, count);
        }
        return output.toString(StandardCharsets.UTF_8.name());
    }

    private static int clamp(int value) {
        return Math.max(0, Math.min(255, value));
    }

    private static double parseMeasure(String value) {
        if (value.trim().isEmpty()) {
            return 0;
        }
        try {
            double parsed = Double.parseDouble(value.trim().replace(',', '.'));
            return Double.isFinite(parsed) && parsed > 0 ? parsed : -1;
        } catch (NumberFormatException exception) {
            return -1;
        }
    }

    private static double[] parseRange(String value) {
        Matcher matcher = Pattern.compile("^\\s*(\\d+(?:[.,]\\d+)?)\\s*[-–]\\s*(\\d+(?:[.,]\\d+)?)\\s*$")
                .matcher(value);
        if (!matcher.matches()) {
            throw new IllegalArgumentException("Rango de talla no válido: " + value);
        }
        return new double[]{
                Double.parseDouble(matcher.group(1).replace(',', '.')),
                Double.parseDouble(matcher.group(2).replace(',', '.'))
        };
    }

    private static String joinSizes(List<SizeRange> ranges) {
        StringBuilder result = new StringBuilder();
        for (SizeRange range : ranges) {
            if (result.length() > 0) {
                result.append(", ");
            }
            result.append(range.label);
            if (!range.european.isEmpty()) {
                result.append(" (EU ").append(range.european).append(')');
            }
        }
        return result.toString();
    }

    private static String formatPrice(long price) {
        return "$" + String.format(Locale.forLanguageTag("es-CL"), "%,d", price);
    }

    private static double[] rgbToHsl(int r, int g, int b) {
        double red = r / 255.0;
        double green = g / 255.0;
        double blue = b / 255.0;
        double max = Math.max(red, Math.max(green, blue));
        double min = Math.min(red, Math.min(green, blue));
        double lightness = (max + min) / 2;
        double hue;
        if (max == min) {
            hue = 0;
        } else if (max == red) {
            hue = ((green - blue) / (max - min)) % 6;
        } else if (max == green) {
            hue = (blue - red) / (max - min) + 2;
        } else {
            hue = (red - green) / (max - min) + 4;
        }
        hue *= 60;
        if (hue < 0) {
            hue += 360;
        }
        return new double[]{hue, 0, lightness};
    }

    private static final class Product {
        final String title;
        final String store;
        final String brand;
        final String category;
        final String url;
        final String imageUrl;
        final long price;
        final String searchKey;
        final String normalizedTitle;

        Product(
                String title,
                String store,
                String brand,
                String category,
                String url,
                String imageUrl,
                long price
        ) {
            this.title = title;
            this.store = store;
            this.brand = brand;
            this.category = category;
            this.url = url;
            this.imageUrl = imageUrl;
            this.price = price;
            this.normalizedTitle = title.toLowerCase(Locale.ROOT);
            this.searchKey = (title + " " + store + " " + brand + " " + category)
                    .toLowerCase(Locale.ROOT);
        }

        String searchable() {
            return searchKey;
        }
    }

    private static final class SizeRange {
        final String label;
        final String european;
        final String us;
        final double[] bust;
        final double[] waist;
        final double[] hip;

        SizeRange(String label, String european, String us, double[] bust, double[] waist, double[] hip) {
            this.label = label;
            this.european = european;
            this.us = us;
            this.bust = bust;
            this.waist = waist;
            this.hip = hip;
        }

        boolean contains(String measure, double value) {
            if (value <= 0) {
                return true;
            }
            double[] range = "busto".equals(measure)
                    ? bust
                    : "cintura".equals(measure) ? waist : hip;
            return range[0] <= value && value <= range[1];
        }

        double distance(String measure, double value) {
            if (value <= 0) {
                return 0;
            }
            double[] range = "busto".equals(measure)
                    ? bust
                    : "cintura".equals(measure) ? waist : hip;
            return Math.max(range[0] - value, Math.max(value - range[1], 0));
        }
    }
}
