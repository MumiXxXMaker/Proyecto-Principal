package com.calcewardrobe.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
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
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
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
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class MainActivity extends Activity {
    private static final int PHOTO_REQUEST = 41;
    private static final String PREFERENCES = "calce_native";
    private static final String API_VERSION = "1";
    private static final int NAVY = Color.rgb(25, 56, 94);
    private static final int BACKGROUND = Color.rgb(244, 248, 252);
    private static final int INK = Color.rgb(34, 48, 65);
    private static final int MUTED = Color.rgb(91, 106, 122);
    private static final int ACCENT = Color.rgb(80, 120, 166);

    private final ExecutorService ioExecutor = Executors.newFixedThreadPool(3);
    private final List<Product> products = new ArrayList<>();
    private final List<SizeRange> sizeRanges = new ArrayList<>();
    private LinearLayout content;
    private LinearLayout navigation;
    private TextView pageTitle;
    private String currentTab = "Inicio";
    private String searchText = "";
    private String selectedStore = "Todas";
    private LinearLayout catalogResults;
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

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(NAVY);
        getWindow().setNavigationBarColor(BACKGROUND);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        loadSavedState();
        loadBundledData();
        buildShell();
        renderTab(currentTab);
        loadServiceConfig();
        loadCatalog();
    }

    @Override
    protected void onDestroy() {
        ioExecutor.shutdownNow();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (!"Inicio".equals(currentTab)) {
            renderTab("Inicio");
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
        try {
            Bitmap bitmap = decodePhoto(uri);
            if (bitmap == null) {
                throw new IOException("No se pudo leer la imagen.");
            }
            selectedPhotoUri = uri;
            selectedPhoto = bitmap;
            saveSelectedPhoto(uri.toString());
            if ("Tu Calce".equals(currentTab)) {
                renderTab(currentTab);
            } else if ("Probador".equals(currentTab)) {
                renderTab(currentTab);
            }
        } catch (IOException exception) {
            showMessage("No se pudo abrir la imagen: " + exception.getMessage());
        }
    }

    private void buildShell() {
        LinearLayout shell = new LinearLayout(this);
        shell.setOrientation(LinearLayout.VERTICAL);
        shell.setBackgroundColor(BACKGROUND);

        LinearLayout header = new LinearLayout(this);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(20), dp(14), dp(20), dp(12));
        header.setBackgroundColor(NAVY);
        header.setOrientation(LinearLayout.VERTICAL);
        TextView brand = text("CALCE  ·  MATICES", 12, Color.rgb(213, 227, 242), true);
        header.addView(brand);
        pageTitle = text("Inicio", 24, Color.WHITE, true);
        header.addView(pageTitle);
        shell.addView(header, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
        ));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(18), dp(18), dp(18), dp(24));
        scroll.addView(content);
        shell.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                0,
                1
        ));

        navigation = new LinearLayout(this);
        navigation.setGravity(Gravity.CENTER);
        navigation.setBackgroundColor(Color.WHITE);
        navigation.setElevation(dp(8));
        shell.addView(navigation, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                dp(64)
        ));
        if (Build.VERSION.SDK_INT >= 35) {
            shell.setOnApplyWindowInsetsListener((view, insets) -> {
                Insets safeInsets = insets.getInsets(
                        WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout()
                );
                header.setPadding(
                        dp(20) + safeInsets.left,
                        dp(14) + safeInsets.top,
                        dp(20) + safeInsets.right,
                        dp(12)
                );
                content.setPadding(
                        dp(18) + safeInsets.left,
                        dp(18),
                        dp(18) + safeInsets.right,
                        dp(24)
                );
                navigation.setPadding(
                        safeInsets.left,
                        0,
                        safeInsets.right,
                        safeInsets.bottom
                );
                ViewGroup.LayoutParams navigationParams = navigation.getLayoutParams();
                navigationParams.height = dp(64) + safeInsets.bottom;
                navigation.setLayoutParams(navigationParams);
                return insets;
            });
        }
        setContentView(shell);
    }

    private void renderTab(String tab) {
        currentTab = tab;
        pageTitle.setText(tab);
        content.removeAllViews();
        if ("Inicio".equals(tab)) {
            renderHome();
        } else if ("Catálogo".equals(tab)) {
            renderCatalog();
        } else if ("Tu Calce".equals(tab)) {
            renderCalce();
        } else if ("Probador".equals(tab)) {
            renderTryOn();
        } else {
            renderAccount();
        }
        renderNavigation();
    }

    private void renderNavigation() {
        navigation.removeAllViews();
        for (String tab : new String[]{"Inicio", "Catálogo", "Tu Calce", "Probador", "Cuenta"}) {
            Button button = new Button(this);
            button.setAllCaps(false);
            button.setText(tab);
            button.setTextSize(10);
            button.setMinWidth(0);
            button.setPadding(dp(2), 0, dp(2), 0);
            button.setTextColor(tab.equals(currentTab) ? NAVY : MUTED);
            button.setBackgroundColor(Color.TRANSPARENT);
            button.setOnClickListener(view -> renderTab(tab));
            navigation.addView(button, new LinearLayout.LayoutParams(0, -1, 1));
        }
    }

    private void renderHome() {
        addText("Tu estilo, tus medidas, tu calce.", 25, INK, true);
        addText(
                "Una app Android nativa. El catálogo y tus medidas básicas se incluyen "
                        + "en el APK; las cuentas y el probador virtual usan servicios en línea.",
                15,
                MUTED,
                false
        );
        addGap(16);
        addCardAction("Explorar catálogo", "Buscar prendas de Vestua, Tricot y Paris.", "Catálogo");
        addCardAction("Calcular mi calce", "Analizar una foto y consultar tallas orientativas.", "Tu Calce");
        addCardAction("Probar una prenda", "Usar el probador virtual con tu foto y una prenda.", "Probador");
        addCardAction("Mi cuenta", "Iniciar sesión para sincronizar y usar servicios protegidos.", "Cuenta");
        addGap(12);
        addText(
                "Las sugerencias de color y talla son orientativas. Confirma la ficha de la tienda antes de comprar.",
                13,
                MUTED,
                false
        );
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
        addText("Catálogo", 22, INK, true);
        addText(
                products.isEmpty()
                        ? "Cargando los productos incluidos en esta versión…"
                        : products.size() + " prendas disponibles sin cargar el sitio web.",
                14,
                MUTED,
                false
        );

        EditText search = editField("Buscar por prenda, marca o tienda");
        search.setText(searchText);
        addTopMargin(content, search, 12);
        search.addTextChangedListener(new TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence value, int start, int count, int after) {}

            @Override
            public void onTextChanged(CharSequence value, int start, int before, int count) {
                searchText = value.toString();
                refreshCatalogResults();
            }

            @Override
            public void afterTextChanged(Editable value) {}
        });

        Spinner stores = new Spinner(this);
        ArrayAdapter<String> adapter = new ArrayAdapter<>(
                this,
                android.R.layout.simple_spinner_item,
                new String[]{"Todas", "Vestua", "Tricot", "Paris"}
        );
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        stores.setAdapter(adapter);
        stores.setSelection(adapter.getPosition(selectedStore));
        stores.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(
                    android.widget.AdapterView<?> parent,
                    View view,
                    int position,
                    long id
            ) {
                selectedStore = String.valueOf(parent.getItemAtPosition(position));
                refreshCatalogResults();
            }

            @Override
            public void onNothingSelected(android.widget.AdapterView<?> parent) {}
        });
        addTopMargin(content, stores, 4);

        catalogResults = new LinearLayout(this);
        catalogResults.setOrientation(LinearLayout.VERTICAL);
        addTopMargin(content, catalogResults, 10);
        refreshCatalogResults();
    }

    private void refreshCatalogResults() {
        if (catalogResults == null) {
            return;
        }
        catalogResults.removeAllViews();
        String query = searchText.trim().toLowerCase(Locale.ROOT);
        int shown = 0;
        for (Product product : products) {
            if (!"Todas".equals(selectedStore) && !selectedStore.equals(product.store)) {
                continue;
            }
            if (!query.isEmpty() && !product.searchable().contains(query)) {
                continue;
            }
            addProductCard(catalogResults, product);
            shown++;
            if (shown == 40) {
                break;
            }
        }
        if (shown == 0) {
            catalogResults.addView(text(
                    products.isEmpty() ? "El catálogo se está cargando." : "No se encontraron prendas.",
                    14,
                    MUTED,
                    false
            ));
        } else {
            catalogResults.addView(text(
                    "Mostrando " + shown + (shown == 40 ? " resultados. Ajusta la búsqueda para acotar." : " resultados."),
                    12,
                    MUTED,
                    false
            ));
        }
    }

    private void addProductCard(LinearLayout parent, Product product) {
        LinearLayout item = card();
        if (!product.imageUrl.isEmpty()) {
            ImageView image = new ImageView(this);
            image.setScaleType(ImageView.ScaleType.CENTER_CROP);
            image.setBackgroundColor(Color.rgb(232, 237, 243));
            item.addView(image, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    dp(170)
            ));
            loadImage(product.imageUrl, image);
        }
        item.addView(text(product.title, 16, INK, true));
        String brand = product.brand.isEmpty() ? product.store : product.brand + " · " + product.store;
        TextView metadata = text(brand + " · " + product.category, 13, MUTED, false);
        addTopMargin(item, metadata, 4);
        if (product.price > 0) {
            addTopMargin(item, text(formatPrice(product.price), 16, NAVY, true), 6);
        }
        LinearLayout actions = new LinearLayout(this);
        actions.setGravity(Gravity.CENTER_VERTICAL);
        Button open = actionButton("Ver tienda");
        open.setOnClickListener(view -> openProduct(product.url));
        actions.addView(open, new LinearLayout.LayoutParams(0, dp(48), 1));
        Button tryOn = actionButton("Probar");
        tryOn.setOnClickListener(view -> {
            selectedProductUrl = product.url;
            renderTab("Probador");
        });
        LinearLayout.LayoutParams second = new LinearLayout.LayoutParams(0, dp(48), 1);
        second.leftMargin = dp(8);
        actions.addView(tryOn, second);
        addTopMargin(item, actions, 10);
        parent.addView(item, matchWrap());
    }

    private void renderCalce() {
        addText("Tu Calce", 22, INK, true);
        addText(
                "Ingresa tus medidas en centímetros y obtén una orientación de talla con "
                        + "la tabla incorporada. La foto se analiza en el dispositivo.",
                14,
                MUTED,
                false
        );
        addText("Medidas corporales", 17, NAVY, true);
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
        addTopMargin(content, bustInput, 8);
        addTopMargin(content, waistInput, 4);
        addTopMargin(content, hipInput, 4);

        Button calculate = actionButton("Calcular talla orientativa");
        addTopMargin(content, calculate, 10);
        fitResult = text("", 15, NAVY, true);
        addTopMargin(content, fitResult, 8);
        calculate.setOnClickListener(view -> calculateSizes());
        if (!bustInput.getText().toString().isEmpty()
                || !waistInput.getText().toString().isEmpty()
                || !hipInput.getText().toString().isEmpty()) {
            calculateSizes();
        }

        addGap(20);
        addText("Análisis de color", 17, NAVY, true);
        Button choose = actionButton(selectedPhoto == null ? "Elegir foto" : "Cambiar foto");
        choose.setOnClickListener(view -> choosePhoto());
        addTopMargin(content, choose, 8);
        if (selectedPhoto != null) {
            ImageView preview = new ImageView(this);
            preview.setImageBitmap(selectedPhoto);
            preview.setScaleType(ImageView.ScaleType.CENTER_CROP);
            addTopMargin(content, preview, 8);
            content.addView(preview, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    dp(220)
            ));
            Button analyze = actionButton("Analizar tonos");
            addTopMargin(content, analyze, 8);
            analyze.setOnClickListener(view -> analyzeColor());
            String saved = getPreferences(0).getString("palette_summary", "");
            if (!saved.isEmpty()) {
                addTopMargin(content, text(saved, 14, MUTED, false), 8);
            }
        }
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
        addText("Probador virtual", 22, INK, true);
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
        addTopMargin(content, text("Sesión: " + accountEmail, 13, MUTED, false), 8);
        Button choose = actionButton(selectedPhoto == null ? "Elegir foto personal" : "Cambiar foto personal");
        choose.setOnClickListener(view -> choosePhoto());
        addTopMargin(content, choose, 8);
        if (selectedPhoto != null) {
            ImageView photo = new ImageView(this);
            photo.setImageBitmap(selectedPhoto);
            photo.setScaleType(ImageView.ScaleType.CENTER_CROP);
            addTopMargin(content, photo, 8);
            content.addView(photo, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    dp(200)
            ));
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
        addText("Mi cuenta", 22, INK, true);
        if (accountEmail != null) {
            addText("Sesión iniciada como " + accountEmail, 15, MUTED, false);
            Button signOut = actionButton("Cerrar sesión");
            addTopMargin(content, signOut, 12);
            signOut.setOnClickListener(view -> {
                getPreferences(0).edit().remove("access_token").remove("account_email").apply();
                accessToken = null;
                accountEmail = null;
                renderTab("Cuenta");
            });
            return;
        }
        addText(
                "La autenticación usa Supabase. Si el proyecto exige CAPTCHA, se debe "
                        + "completar el desafío habilitado por el administrador.",
                14,
                MUTED,
                false
        );
        EditText email = editField("Correo electrónico");
        email.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
        EditText password = editField("Contraseña");
        password.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
        addTopMargin(content, email, 10);
        addTopMargin(content, password, 6);
        Button signIn = actionButton("Iniciar sesión");
        addTopMargin(content, signIn, 10);
        TextView status = text("", 14, MUTED, false);
        addTopMargin(content, status, 8);
        signIn.setOnClickListener(view -> authenticate(email, password, status, false));
        Button signUp = actionButton("Crear cuenta");
        addTopMargin(content, signUp, 6);
        signUp.setOnClickListener(view -> authenticate(email, password, status, true));
        if (serviceConfig == null) {
            status.setText("Conectando con el servicio de cuentas…");
        }
    }

    private void authenticate(EditText emailField, EditText passwordField, TextView status, boolean signUp) {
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
                readProducts("catalog_womenswear.json", loaded, false);
                readProducts("catalog_vestua.json", loaded, true);
                Collections.sort(loaded, Comparator.comparing(
                        item -> item.title.toLowerCase(Locale.ROOT)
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
            throws IOException, JSONException {
        try (InputStream input = getAssets().open(assetName)) {
            JSONObject root = new JSONObject(readText(input));
            JSONArray values = root.optJSONArray("products");
            if (values == null) {
                throw new JSONException("El archivo " + assetName + " no contiene productos.");
            }
            for (int index = 0; index < values.length(); index++) {
                JSONObject item = values.getJSONObject(index);
                target.add(new Product(
                        item.optString("title"),
                        vestua ? "Vestua" : item.optString("store"),
                        item.optString("brand"),
                        item.optString("type", item.optString("catalog_categories")),
                        item.optString("url"),
                        item.optString("image_url"),
                        item.optLong("price_clp", 0)
                ));
            }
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
        while (bounds.outWidth / sample > 1600 || bounds.outHeight / sample > 1600) {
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
        if (!url.startsWith("https://")) {
            return;
        }
        ioExecutor.execute(() -> {
            try {
                java.net.HttpURLConnection connection =
                        (java.net.HttpURLConnection) new java.net.URL(url).openConnection();
                connection.setConnectTimeout(10000);
                connection.setReadTimeout(15000);
                connection.setInstanceFollowRedirects(true);
                Bitmap bitmap;
                try (InputStream input = connection.getInputStream()) {
                    bitmap = BitmapFactory.decodeStream(input);
                } finally {
                    connection.disconnect();
                }
                if (bitmap != null) {
                    runOnUiThread(() -> target.setImageBitmap(bitmap));
                }
            } catch (IOException ignored) {
                runOnUiThread(() -> target.setVisibility(View.GONE));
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
            try {
                selectedPhotoUri = Uri.parse(savedUri);
                selectedPhoto = decodePhoto(selectedPhotoUri);
            } catch (IOException | SecurityException ignored) {
                selectedPhotoUri = null;
                selectedPhoto = null;
            }
        }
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
        view.setBackgroundColor(Color.WHITE);
        view.setElevation(dp(2));
        return view;
    }

    private EditText editField(String hint) {
        EditText field = new EditText(this);
        field.setSingleLine(true);
        field.setTextSize(15);
        field.setHint(hint);
        field.setPadding(dp(12), dp(8), dp(12), dp(8));
        field.setBackgroundColor(Color.WHITE);
        return field;
    }

    private Button actionButton(String label) {
        Button button = new Button(this);
        button.setAllCaps(false);
        button.setText(label);
        button.setTextColor(Color.WHITE);
        button.setBackgroundTintList(android.content.res.ColorStateList.valueOf(ACCENT));
        return button;
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        if (bold) {
            view.setTypeface(null, android.graphics.Typeface.BOLD);
        }
        return view;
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
        }

        String searchable() {
            return (title + " " + store + " " + brand + " " + category)
                    .toLowerCase(Locale.ROOT);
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
