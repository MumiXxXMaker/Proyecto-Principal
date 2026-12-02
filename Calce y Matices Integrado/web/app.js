let resolveAuthStateReady;
window.calceAuthStateReady = new Promise(resolve => {
  resolveAuthStateReady = resolve;
});
const initialPageQuery = new URLSearchParams(window.location.search);
const initialPageView = initialPageQuery.get("view");
const isFreshTuCalceEntry = (
  initialPageView === "home"
  || (!initialPageView && initialPageQuery.has("wizard_step"))
);

const protectedPagePanelIds = {
  home: "home-panel",
  "try-on": "try-on-panel",
  profile: "profile-panel",
};

const setProtectedPageVisibility = isAuthenticated => {
  const view = new URLSearchParams(window.location.search).get("view");
  const panelId = protectedPagePanelIds[view];
  if (!panelId) return;
  const panel = document.getElementById(panelId);
  if (panel) panel.hidden = !isAuthenticated;
  if (isAuthenticated) {
    window.dispatchEvent(new CustomEvent("calce:protected-page-visible", {
      detail: { view },
    }));
  }
};

const finishAuthStateInitialization = isAuthenticated => {
  setProtectedPageVisibility(isAuthenticated);
  if (!resolveAuthStateReady) return;
  resolveAuthStateReady(isAuthenticated);
  resolveAuthStateReady = null;
};

const profileTabList = document.querySelector('[role="tablist"][aria-label="Secciones de Mi Perfil"]');
const profileTabButtons = Array.from(
  profileTabList?.querySelectorAll('[role="tab"][data-profile-tab]') || [],
);
const profileTabPanels = Array.from(
  document.querySelectorAll("[data-profile-tab-panel]"),
);
const activateProfileTab = (name, { focus = false, updateHash = false } = {}) => {
  const activeTab = profileTabButtons.find(tab => tab.dataset.profileTab === name);
  const activePanel = profileTabPanels.find(panel => panel.dataset.profileTabPanel === name);
  if (!activeTab || !activePanel) return;
  profileTabButtons.forEach(tab => {
    const selected = tab === activeTab;
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
  });
  profileTabPanels.forEach(panel => {
    panel.hidden = panel !== activePanel;
  });
  if (updateHash && window.location.hash !== `#${activePanel.id}`) {
    window.history.replaceState(
      window.history.state,
      "",
      `${window.location.pathname}${window.location.search}#${activePanel.id}`,
    );
  }
  if (focus) activeTab.focus();
};
if (profileTabButtons.length && profileTabPanels.length) {
  profileTabButtons.forEach(tab => {
    tab.addEventListener("click", () => {
      activateProfileTab(tab.dataset.profileTab, { updateHash: true });
    });
  });
  profileTabList.addEventListener("keydown", event => {
    const currentIndex = profileTabButtons.indexOf(event.target);
    if (currentIndex < 0) return;
    let nextIndex;
    if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % profileTabButtons.length;
    else if (event.key === "ArrowLeft") {
      nextIndex = (currentIndex - 1 + profileTabButtons.length) % profileTabButtons.length;
    } else if (event.key === "Home") nextIndex = 0;
    else if (event.key === "End") nextIndex = profileTabButtons.length - 1;
    else return;
    event.preventDefault();
    activateProfileTab(profileTabButtons[nextIndex].dataset.profileTab, {
      focus: true,
      updateHash: true,
    });
  });
  const tabFromHash = ["payment", "address"].find(name =>
    window.location.hash === `#profile-${name}`,
  ) || "account";
  activateProfileTab(tabFromHash);
  window.addEventListener("hashchange", () => {
    const hashTab = ["payment", "address"].find(name =>
      window.location.hash === `#profile-${name}`,
    ) || "account";
    activateProfileTab(hashTab);
  });
}

const readJsonResponse = async (response, endpoint) => {
  const body = await response.text();
  const contentType = response.headers.get("content-type") || "sin Content-Type";
  if (!body.trim()) {
    throw new Error(
      `${endpoint}: respuesta vacía (HTTP ${response.status}, ${contentType}).`,
    );
  }
  try {
    return JSON.parse(body);
  } catch (error) {
    if (error instanceof SyntaxError) {
      throw new Error(
        `${endpoint}: respuesta no JSON (HTTP ${response.status}, ${contentType}).`,
      );
    }
    throw error;
  }
};

const catalogSelectionStorageKey = "calce-selected-catalog-garments";
let tryOnPhotoSavePromise = Promise.resolve(true);
const readSelectedCatalogGarments = () => {
  const savedSelection = sessionStorage.getItem(catalogSelectionStorageKey);
  if (!savedSelection) return [];
  const products = JSON.parse(savedSelection);
  if (!Array.isArray(products)) return [];
  return products.filter(product =>
    product &&
    typeof product.product_url === "string" &&
    product.product_url,
  );
};
const clearSelectedCatalogGarments = () => {
  try {
    sessionStorage.removeItem(catalogSelectionStorageKey);
  } catch (error) {
    console.error("No se pudo reiniciar la selección del catálogo.", error);
    return false;
  }
  window.dispatchEvent(new Event("calce:catalog-selection-cleared"));
  return true;
};

const sizeMeasureDefinitions = [
  { fieldName: "bust", label: "Busto", rangeKey: "Bust" },
  { fieldName: "waist", label: "Cintura", rangeKey: "Waist" },
  { fieldName: "hip", label: "Cadera", rangeKey: "Hip" },
];
const readEnteredSizeMeasures = () => sizeMeasureDefinitions.flatMap(
  ({ fieldName, label, rangeKey }) => {
    const field = document.querySelector(`[name="${fieldName}"]`);
    const value = Number.parseFloat(field?.value.replace(",", ".") ?? "");
    return Number.isFinite(value) && value > 0
      ? [{ value, label, rangeKey }]
      : [];
  },
);
let standardSizeElementsCache;
const standardSizeElements = () => {
  if (!standardSizeElementsCache) {
    standardSizeElementsCache = Array.from(
      document.querySelectorAll("[data-standard-size]"),
    );
  }
  return standardSizeElementsCache;
};
const recommendStandardSizeRanges = (
  enteredMeasures = readEnteredSizeMeasures(),
) => {
  const sizes = standardSizeElements();
  if (!enteredMeasures.length || !sizes.length) {
    return { sizes: [], exactMatch: false };
  }
  const rangesFor = size => enteredMeasures.map(({ value, rangeKey }) => {
    const minimum = Number(size.dataset[`size${rangeKey}Min`]);
    const maximum = Number(size.dataset[`size${rangeKey}Max`]);
    return {
      compatible: value >= minimum && value <= maximum,
      distance: Math.max(minimum - value, value - maximum, 0),
    };
  });
  const exactSizes = sizes.filter(
    size => rangesFor(size).every(range => range.compatible),
  );
  if (exactSizes.length) return { sizes: exactSizes, exactMatch: true };

  const distances = sizes.map(size => rangesFor(size)
    .reduce((total, range) => total + range.distance, 0));
  const minimumDistance = Math.min(...distances);
  return {
    sizes: sizes.filter((_, index) =>
      Math.abs(distances[index] - minimumDistance) < 1e-9,
    ),
    exactMatch: false,
  };
};
let parisSizeFitContextCache;
const getParisSizeFitContext = (enteredMeasures = readEnteredSizeMeasures()) => {
  const cacheKey = JSON.stringify(
    enteredMeasures.map(({ value, rangeKey }) => [rangeKey, value]),
  );
  if (parisSizeFitContextCache?.cacheKey === cacheKey) {
    return parisSizeFitContextCache;
  }
  const sizes = standardSizeElements();
  parisSizeFitContextCache = {
    cacheKey,
    sizes,
    standardLabels: new Set(
      sizes.map(size => normalizeSizeOption(size.dataset.sizeLabel || "")),
    ),
    recommendation: recommendStandardSizeRanges(enteredMeasures),
    descriptions: new Map(),
  };
  return parisSizeFitContextCache;
};
const normalizeSizeOption = size => size.trim().toLocaleUpperCase("es-CL")
  .replace(/\s+/g, "");
const getParisSizeFitDescription = (
  sizeLabel,
  fitContext = getParisSizeFitContext(),
) => {
  const normalizedLabel = normalizeSizeOption(sizeLabel);
  if (fitContext.descriptions.has(normalizedLabel)) {
    return fitContext.descriptions.get(normalizedLabel);
  }
  const { sizes, standardLabels, recommendation } = fitContext;
  const labelParts = normalizedLabel.split(/[/-]/).filter(Boolean);
  const isStandardAlphaRange = labelParts.length > 1
    && labelParts.every(part => standardLabels.has(part));
  const equivalentSizes = sizes.filter(size => {
    const standardLabel = normalizeSizeOption(size.dataset.sizeLabel || "");
    const european = normalizeSizeOption(size.dataset.sizeEu || "");
    const us = normalizeSizeOption(size.dataset.sizeUs || "");
    const europeanParts = european.split(/[/-]/).filter(Boolean);
    const usParts = us.split(/[/-]/).filter(Boolean);
    return normalizedLabel === standardLabel
      || normalizedLabel === european
      || normalizedLabel === us
      || (
        /^\d+$/.test(normalizedLabel)
        && (europeanParts.includes(normalizedLabel) || usParts.includes(normalizedLabel))
      )
      || (isStandardAlphaRange && labelParts.includes(standardLabel));
  });
  let description;
  if (!equivalentSizes.length) {
    description = "Sin equivalencia de medidas";
  } else if (!recommendation.sizes.length) {
    description = "Ingresa tus medidas";
  } else {
    const recommendedIndices = recommendation.sizes
      .map(size => sizes.indexOf(size))
      .filter(index => index >= 0);
    if (!recommendedIndices.length) {
      description = "Revisa el ajuste";
    } else {
      const smallestRecommendedIndex = Math.min(...recommendedIndices);
      const largestRecommendedIndex = Math.max(...recommendedIndices);
      const descriptions = new Set(equivalentSizes.map(size => {
        const index = sizes.indexOf(size);
        if (recommendation.exactMatch && recommendedIndices.includes(index)) {
          return "Podría quedarte bien";
        }
        if (
          recommendedIndices.includes(index)
          || Math.min(...recommendedIndices.map(value => Math.abs(index - value))) <= 1
        ) {
          return "Revisa el ajuste";
        }
        if (index > largestRecommendedIndex) return "Podría quedar holgada";
        if (index < smallestRecommendedIndex) return "Podría quedar estrecha";
        return "Revisa el ajuste";
      }));
      description = descriptions.size === 1
        ? descriptions.values().next().value
        : "Revisa el ajuste";
    }
  }
  fitContext.descriptions.set(normalizedLabel, description);
  return description;
};
const updateParisSizeSelect = (sizeSelect, fitContext) => {
  if (!sizeSelect || sizeSelect.tagName !== "SELECT") return;
  const context = fitContext || getParisSizeFitContext();
  Array.from(sizeSelect.options).forEach(option => {
    if (!option.value) return;
    if (option.disabled) {
      option.classList.add("catalog-size-unavailable");
      option.textContent = `${option.value} — Sin stock`;
      return;
    }
    option.classList.remove("catalog-size-unavailable");
    option.textContent =
      `${option.value} — ${getParisSizeFitDescription(option.value, context)}`;
  });
};
const refreshParisSizeSelects = () => {
  const fitContext = getParisSizeFitContext();
  document.querySelectorAll("select[data-catalog-size-choice]")
    .forEach(select => updateParisSizeSelect(select, fitContext));
};
document.querySelectorAll('[name="bust"], [name="waist"], [name="hip"]')
  .forEach(field => field.addEventListener("input", refreshParisSizeSelects));

(() => {
  const storageKey = "calce-shopping-cart";
  const status = document.querySelector("[data-cart-status]");
  const cartLink = document.querySelector(".cart-link");
  const countBadge = document.querySelector("[data-cart-count]");
  const cartPanel = document.querySelector('[data-page-panel="cart"]');
  const emptyState = cartPanel?.querySelector("[data-cart-empty]");
  const cartContent = cartPanel?.querySelector("[data-cart-content]");
  const cartList = cartPanel?.querySelector("[data-cart-items]");
  const itemCount = cartPanel?.querySelector("[data-cart-item-count]");
  const total = cartPanel?.querySelector("[data-cart-total]");
  const recommendationsDialog = cartPanel?.querySelector(
    "[data-cart-recommendations-dialog]",
  );
  const recommendationsClose = recommendationsDialog?.querySelector(
    "[data-cart-recommendations-close]",
  );
  const recommendationCards = Array.from(
    recommendationsDialog?.querySelectorAll("[data-cart-recommendations-outfits] > .storefront-outfit") || [],
  );
  let activeRecommendations = [];
  let activeRecommendation = 0;

  const showRecommendation = index => {
    if (!activeRecommendations.length) return;
    activeRecommendation = (index + activeRecommendations.length) % activeRecommendations.length;
    const activeCard = activeRecommendations[activeRecommendation];
    recommendationCards.forEach((card, cardIndex) => {
      const isActive = card === activeCard;
      card.hidden = !isActive;
      card.setAttribute("aria-hidden", String(!isActive));
    });
  };

  const chooseRecommendations = () => {
    const shuffled = [...recommendationCards];
    for (let index = shuffled.length - 1; index > 0; index -= 1) {
      const swapIndex = Math.floor(Math.random() * (index + 1));
      [shuffled[index], shuffled[swapIndex]] = [shuffled[swapIndex], shuffled[index]];
    }
    activeRecommendations = shuffled.slice(0, Math.min(3, shuffled.length));
    const cardSignature = card => Array.from(
      card.querySelectorAll(".cart-recommendation-image"),
      link => link.href,
    ).sort().join(",");
    try {
      const previousSignatures = new Set(
        (sessionStorage.getItem("calce-recommended-outfits") || "")
          .split("|")
          .filter(Boolean),
      );
      const newCombinations = shuffled.filter(card => !previousSignatures.has(cardSignature(card)));
      if (newCombinations.length >= Math.min(3, shuffled.length)) {
        activeRecommendations = newCombinations.slice(0, 3);
      }
      sessionStorage.setItem(
        "calce-recommended-outfits",
        activeRecommendations.map(cardSignature).join("|"),
      );
    } catch (error) {
      console.warn("No se pudo recordar la selección anterior de conjuntos.", error);
    }
    showRecommendation(0);
  };

  recommendationsDialog?.querySelector("[data-cart-recommendations-previous]")
    ?.addEventListener("click", () => showRecommendation(activeRecommendation - 1));
  recommendationsDialog?.querySelector("[data-cart-recommendations-next]")
    ?.addEventListener("click", () => showRecommendation(activeRecommendation + 1));
  const currency = new Intl.NumberFormat("es-CL", {
    style: "currency",
    currency: "CLP",
    maximumFractionDigits: 0,
  });

  const reportStorageError = error => {
    if (status) {
      status.textContent = "No se pudo guardar el carrito en este navegador.";
    }
    console.error("No se pudo acceder al carrito guardado.", error);
  };

  const normalizeCartItem = item => {
    if (!item || typeof item !== "object" || Array.isArray(item)) return null;
    try {
      const productUrl = new URL(item.product_url);
      if (productUrl.protocol !== "https:" || !item.title) return null;
      const imageUrl = typeof item.image_url === "string" && item.image_url
        ? new URL(item.image_url)
        : null;
      const price = item.price_clp;
      const quantity = item.quantity === undefined ? 1 : item.quantity;
      if (!Number.isSafeInteger(quantity) || quantity < 1) return null;
      return {
        product_url: productUrl.href,
        image_url: imageUrl?.protocol === "https:" ? imageUrl.href : "",
        store: typeof item.store === "string" ? item.store : "",
        brand: typeof item.brand === "string" ? item.brand : "",
        title: String(item.title),
        size: typeof item.size === "string" ? item.size : "",
        quantity,
        price_clp: Number.isFinite(price) && price >= 0 ? price : null,
      };
    } catch (error) {
      if (error instanceof TypeError) return null;
      throw error;
    }
  };

  const readCart = () => {
    try {
      const savedCart = localStorage.getItem(storageKey);
      if (!savedCart) return [];
      const parsedCart = JSON.parse(savedCart);
      if (!Array.isArray(parsedCart)) {
        throw new Error("El carrito guardado no es una lista.");
      }
      return parsedCart.map(normalizeCartItem).filter(Boolean);
    } catch (error) {
      reportStorageError(error);
      return [];
    }
  };

  let items = readCart();

  const closeRecommendations = () => {
    if (recommendationsDialog?.open) recommendationsDialog.close();
  };

  recommendationsClose?.addEventListener("click", closeRecommendations);
  recommendationsDialog?.querySelector("[data-cart-recommendations-decline]")
    ?.addEventListener("click", closeRecommendations);
  recommendationsDialog?.addEventListener("click", event => {
    if (event.target === recommendationsDialog) closeRecommendations();
  });
  if (recommendationsDialog && cartPanel && !cartPanel.hidden) {
    requestAnimationFrame(() => {
      if (!recommendationsDialog.open) {
        chooseRecommendations();
        recommendationsDialog.showModal();
      }
    });
  }

  const updateAddButtons = () => {
    document.querySelectorAll("[data-cart-add]").forEach(button => {
      const card = button.closest("[data-catalog-card]");
      const productUrl = card?.querySelector(".catalog-buy-link")?.href;
      const inCart = items.some(item => item.product_url === productUrl);
      const title = card?.querySelector(".catalog-item-info h3")?.textContent?.trim();
      button.disabled = inCart;
      const quantityInput = card?.querySelector("[data-catalog-quantity]");
      const sizeInput = card?.querySelector("[data-catalog-size-choice]");
      if (quantityInput) quantityInput.disabled = inCart;
      if (sizeInput) sizeInput.disabled = inCart;
      const label = inCart
        ? `Ya está en el carrito: ${title || "esta prenda"}`
        : `Añadir ${title || "esta prenda"} al carrito`;
      button.setAttribute("aria-label", label);
      button.title = inCart ? label : "Añadir al carrito";
      const visibleLabel = button.querySelector(".catalog-cart-add-label");
      if (visibleLabel) {
        visibleLabel.textContent = inCart ? "En el carrito" : "Añadir al carrito";
      }
    });
  };

  const createElement = (tagName, className, text) => {
    const element = document.createElement(tagName);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  };

  const renderCart = () => {
    const count = items.reduce((sum, item) => sum + item.quantity, 0);
    if (countBadge) {
      countBadge.hidden = count === 0;
      countBadge.textContent = String(count);
    }
    if (cartLink) {
      cartLink.setAttribute(
        "aria-label",
        `Carrito de compras, ${count} ${count === 1 ? "producto" : "productos"}`,
      );
    }
    if (emptyState) emptyState.hidden = count !== 0;
    if (cartContent) cartContent.hidden = count === 0;
    if (itemCount) itemCount.textContent = String(count);
    if (total) {
      const hasUnknownPrice = items.some(item => item.price_clp === null);
      total.textContent = hasUnknownPrice
        ? "No disponible"
        : currency.format(items.reduce(
          (sum, item) => sum + item.price_clp * item.quantity,
          0,
        ));
    }

    if (cartList) {
      cartList.replaceChildren();
      items.forEach(item => {
        const row = createElement("article", "cart-item");
        const image = createElement("img");
        image.src = item.image_url || "/assets/calce-isotipo.png";
        image.alt = `Imagen referencial de ${item.title}`;
        row.append(image);

        const info = createElement("div", "cart-item-info");
        info.append(createElement(
          "span",
          "cart-item-store",
          [item.store, item.brand].filter(Boolean).join(" · "),
        ));
        info.append(createElement("h2", "", item.title));
        info.append(createElement(
          "span",
          "cart-item-size",
          `${item.store === "Vestua" ? "Talla publicada" : "Talla elegida"}: ${item.size || "No indicada"}`,
        ));
        info.append(createElement(
          "span",
          "cart-item-quantity",
          `Cantidad: ${item.quantity}`,
        ));
        info.append(createElement(
          "strong",
          "cart-item-price",
          item.price_clp === null
            ? "Precio no disponible"
            : `Subtotal: ${currency.format(item.price_clp * item.quantity)}`,
        ));
        row.append(info);

        const actions = createElement("div", "cart-item-actions");
        const storeLink = createElement("a", "", `Ver en ${item.store || "la tienda"}`);
        storeLink.href = item.product_url;
        storeLink.target = "_blank";
        storeLink.rel = "noopener noreferrer";
        actions.append(storeLink);
        const removeButton = createElement("button", "cart-item-remove", "Quitar");
        removeButton.type = "button";
        removeButton.dataset.cartRemove = item.product_url;
        removeButton.setAttribute("aria-label", `Quitar ${item.title} del carrito`);
        actions.append(removeButton);
        row.append(actions);
        cartList.append(row);
      });
    }
    updateAddButtons();
  };

  const saveCart = nextItems => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(nextItems));
      items = nextItems;
      renderCart();
      return true;
    } catch (error) {
      reportStorageError(error);
      return false;
    }
  };

  document.addEventListener("click", event => {
    if (!(event.target instanceof Element)) return;
    const addButton = event.target.closest("[data-cart-add]");
    if (addButton) {
      const card = addButton.closest("[data-catalog-card]");
      const productLink = card?.querySelector(".catalog-buy-link");
      const title = card?.querySelector(".catalog-item-info h3")?.textContent?.trim();
      if (!card || !productLink || !title) {
        if (status) status.textContent = "No se pudo identificar el producto.";
        return;
      }
      const productUrl = productLink.href;
      if (items.some(item => item.product_url === productUrl)) return;
      const quantityInput = card.querySelector("[data-catalog-quantity]");
      const sizeInput = card.querySelector("[data-catalog-size-choice]");
      const quantity = quantityInput ? Number(quantityInput.value) : 1;
      const size = sizeInput
        ? sizeInput.value.trim()
        : card.dataset.catalogSize || "";
      const selectedSizeOption = sizeInput?.tagName === "SELECT"
        ? sizeInput.selectedOptions[0]
        : null;
      if (!Number.isSafeInteger(quantity) || quantity < 1) {
        if (status) status.textContent = "Indica una cantidad válida (mínimo 1).";
        quantityInput?.focus();
        return;
      }
      if (sizeInput && (!size || selectedSizeOption?.disabled)) {
        if (status) {
          status.textContent = selectedSizeOption?.disabled
            ? `La talla ${size} no tiene stock.`
            : "Indica la talla que llevarás.";
        }
        sizeInput.focus();
        return;
      }
      const rawPrice = card.dataset.catalogPrice;
      const parsedPrice = rawPrice ? Number(rawPrice) : Number.NaN;
      const item = normalizeCartItem({
        product_url: productUrl,
        image_url: card.querySelector(".catalog-image")?.src || "",
        store: card.dataset.catalogStore || "",
        brand: card.dataset.catalogBrand || "",
        title,
        size,
        quantity,
        price_clp: Number.isFinite(parsedPrice) ? parsedPrice : null,
      });
      if (!item) {
        if (status) status.textContent = "No se pudo agregar este producto al carrito.";
        return;
      }
      if (!saveCart([...items, item])) return;
      if (status) status.textContent = `${title} se agregó al carrito.`;
      return;
    }

    const removeButton = event.target.closest("[data-cart-remove]");
    if (removeButton) {
      const productUrl = removeButton.dataset.cartRemove;
      saveCart(items.filter(item => item.product_url !== productUrl));
      return;
    }

  });

  window.addEventListener("calce:add-to-cart", event => {
    const detail = event.detail;
    if (!detail || !Array.isArray(detail.products)) return;
    const normalizedProducts = detail.products
      .map(normalizeCartItem)
      .filter(Boolean);
    const knownUrls = new Set(items.map(item => item.product_url));
    const additions = normalizedProducts.filter(item => {
      if (knownUrls.has(item.product_url)) return false;
      knownUrls.add(item.product_url);
      return true;
    });
    detail.addedCount = additions.length;
    detail.invalidCount = detail.products.length - normalizedProducts.length;
    detail.saved = additions.length === 0 || saveCart([...items, ...additions]);
  });

  window.addEventListener("storage", event => {
    if (event.key !== storageKey) return;
    items = readCart();
    renderCart();
  });

  window.addEventListener("calce:clear-shopping-cart", () => {
    try {
      localStorage.removeItem(storageKey);
      items = [];
      closeRecommendations();
      renderCart();
    } catch (error) {
      if (status) status.textContent = "No se pudo borrar el carrito guardado.";
      console.error("No se pudo borrar el carrito guardado.", error);
    }
  });

  window.addEventListener("calce:catalog-cards-rendered", updateAddButtons);

  renderCart();
})();

(() => {
  const storageKey = "calce-favorite-products";
  const catalogStatus = document.querySelector("[data-catalog-favorite-status]");
  const favoritesPanel = document.querySelector('[data-page-panel="favorites"]');
  const favoritesStatus = favoritesPanel?.querySelector("[data-favorites-status]");
  const favoritesList = favoritesPanel?.querySelector("[data-favorites-list]");
  const favoritesEmpty = favoritesPanel?.querySelector("[data-favorites-empty]");
  const currency = new Intl.NumberFormat("es-CL", {
    style: "currency",
    currency: "CLP",
    maximumFractionDigits: 0,
  });

  const setStatus = message => {
    const status = favoritesPanel && !favoritesPanel.hidden
      ? favoritesStatus
      : catalogStatus;
    if (status) status.textContent = message;
  };
  const reportStorageError = (message, error) => {
    setStatus(message);
    console.error(message, error);
  };
  const normalizeProduct = product => {
    if (!product || typeof product !== "object" || Array.isArray(product)) return null;
    try {
      const productUrl = new URL(product.product_url);
      if (
        productUrl.protocol !== "https:"
        || typeof product.title !== "string"
        || !product.title.trim()
      ) {
        return null;
      }
      let imageUrl = "";
      if (typeof product.image_url === "string" && product.image_url) {
        try {
          const parsedImageUrl = new URL(product.image_url);
          if (parsedImageUrl.protocol === "https:") {
            imageUrl = parsedImageUrl.href;
          }
        } catch (error) {
          if (!(error instanceof TypeError)) throw error;
        }
      }
      return {
        product_url: productUrl.href,
        image_url: imageUrl,
        store: typeof product.store === "string" ? product.store : "",
        brand: typeof product.brand === "string" ? product.brand : "",
        title: product.title,
        size: typeof product.size === "string" ? product.size : "",
        type: typeof product.type === "string" ? product.type : "",
        fit_label: typeof product.fit_label === "string" ? product.fit_label : "",
        fit_badge: typeof product.fit_badge === "string" ? product.fit_badge : "",
        fit_badge_class: ["tight", "loose", "partial"].includes(product.fit_badge_class)
          ? product.fit_badge_class
          : "partial",
        available_sizes: Array.isArray(product.available_sizes)
          ? Array.from(new Set(
            product.available_sizes
              .filter(size => typeof size === "string" && size.trim())
              .map(size => size.trim()),
          ))
          : [],
        out_of_stock_sizes: Array.isArray(product.out_of_stock_sizes)
          ? Array.from(new Set(
            product.out_of_stock_sizes
              .filter(size => typeof size === "string" && size.trim())
              .map(size => size.trim()),
          ))
          : [],
        price_clp: Number.isFinite(product.price_clp) && product.price_clp >= 0
          ? product.price_clp
          : null,
      };
    } catch (error) {
      if (error instanceof TypeError) return null;
      throw error;
    }
  };
  const readFavorites = () => {
    try {
      const saved = localStorage.getItem(storageKey);
      if (!saved) return [];
      const parsed = JSON.parse(saved);
      if (!Array.isArray(parsed)) throw new Error("Favoritos no es una lista.");
      return parsed.map(normalizeProduct).filter(Boolean);
    } catch (error) {
      reportStorageError("No se pudieron leer tus Favoritos.", error);
      return [];
    }
  };

  let favorites = readFavorites();

  const createHeartButton = product => {
    const button = document.createElement("button");
    button.className = "catalog-favorite-toggle";
    button.type = "button";
    button.dataset.favoriteToggle = "";
    button.dataset.productUrl = product.product_url;
    button.dataset.productTitle = product.title;
    const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    icon.setAttribute("aria-hidden", "true");
    icon.setAttribute("viewBox", "0 0 24 24");
    icon.setAttribute("focusable", "false");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute(
      "d",
      "M20.8 4.6a5.6 5.6 0 0 0-7.9 0L12 5.5l-.9-.9a5.6 5.6 0 0 0-7.9 7.9L12 21l8.8-8.5a5.6 5.6 0 0 0 0-7.9z",
    );
    icon.append(path);
    const hiddenLabel = document.createElement("span");
    hiddenLabel.className = "visually-hidden";
    hiddenLabel.textContent = "Quitar de Favoritos";
    button.append(icon, hiddenLabel);
    return button;
  };

  const createCartButton = product => {
    const button = document.createElement("button");
    button.className = "catalog-cart-add";
    button.type = "button";
    button.dataset.cartAdd = "";
    button.title = "Añadir al carrito";
    button.setAttribute("aria-label", `Añadir ${product.title} al carrito`);
    const label = document.createElement("span");
    label.className = "catalog-cart-add-label";
    label.textContent = "Añadir al carrito";
    const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    icon.setAttribute("aria-hidden", "true");
    icon.setAttribute("viewBox", "0 0 24 24");
    icon.setAttribute("focusable", "false");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute(
      "d",
      "M3 4h2l2.2 11.1a2 2 0 0 0 2 1.6h8.6a2 2 0 0 0 1.9-1.4L22 9H7",
    );
    const frontWheel = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    frontWheel.setAttribute("cx", "10");
    frontWheel.setAttribute("cy", "20");
    frontWheel.setAttribute("r", "1.25");
    const backWheel = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    backWheel.setAttribute("cx", "18");
    backWheel.setAttribute("cy", "20");
    backWheel.setAttribute("r", "1.25");
    icon.append(path, frontWheel, backWheel);
    button.append(label, icon);
    return button;
  };

  const createPurchaseControls = product => {
    if (product.store === "Vestua") return null;
    const controls = document.createElement("div");
    controls.className = "catalog-purchase-controls";

    const quantityLabel = document.createElement("label");
    quantityLabel.className = "catalog-purchase-field";
    const quantityCaption = document.createElement("span");
    quantityCaption.textContent = "Cantidad";
    const quantityInput = document.createElement("input");
    quantityInput.type = "number";
    quantityInput.min = "1";
    quantityInput.step = "1";
    quantityInput.value = "1";
    quantityInput.inputMode = "numeric";
    quantityInput.dataset.catalogQuantity = "";
    quantityLabel.append(quantityCaption, quantityInput);

    const sizeLabel = document.createElement("label");
    sizeLabel.className = "catalog-purchase-field";
    const sizeCaption = document.createElement("span");
    sizeCaption.textContent = "Talla a llevar";
    sizeLabel.append(sizeCaption);
    if (product.store === "Paris" && product.available_sizes.length) {
      const sizeSelect = document.createElement("select");
      sizeSelect.dataset.catalogSizeChoice = "";
      sizeSelect.required = true;
      const outOfStockSizes = new Set(
        product.out_of_stock_sizes.map(normalizeSizeOption),
      );
      const placeholder = document.createElement("option");
      placeholder.value = "";
      placeholder.textContent = "Selecciona una talla";
      placeholder.disabled = true;
      placeholder.selected = true;
      sizeSelect.append(placeholder);
      product.available_sizes.forEach(size => {
        const option = document.createElement("option");
        option.value = size;
        option.textContent = size;
        option.disabled = outOfStockSizes.has(normalizeSizeOption(size));
        sizeSelect.append(option);
      });
      updateParisSizeSelect(sizeSelect);
      sizeLabel.append(sizeSelect);
    } else {
      const sizeInput = document.createElement("input");
      sizeInput.type = "text";
      sizeInput.maxLength = 32;
      sizeInput.autocomplete = "off";
      sizeInput.placeholder = "Ej.: M";
      sizeInput.required = true;
      sizeInput.dataset.catalogSizeChoice = "";
      sizeLabel.append(sizeInput);
    }

    controls.append(quantityLabel, sizeLabel);
    return controls;
  };

  const updateFavoriteButtons = () => {
    document.querySelectorAll("[data-favorite-toggle]").forEach(button => {
      const card = button.closest("[data-catalog-card]");
      const productUrl = button.dataset.productUrl
        || card?.querySelector(".catalog-buy-link")?.href;
      const productTitle = button.dataset.productTitle
        || card?.querySelector(".catalog-item-info h3")?.textContent?.trim()
        || "esta prenda";
      if (!productUrl) return;
      button.dataset.productUrl = productUrl;
      button.dataset.productTitle = productTitle;
      const isFavorite = favorites.some(
        favorite => favorite.product_url === productUrl,
      );
      button.setAttribute("aria-pressed", String(isFavorite));
      const label = isFavorite
        ? `Quitar ${productTitle} de Favoritos`
        : `Agregar ${productTitle} a Favoritos`;
      button.setAttribute("aria-label", label);
      button.title = label;
      const hiddenLabel = button.querySelector(".visually-hidden");
      if (hiddenLabel) hiddenLabel.textContent = label;
    });
  };

  const renderFavorites = () => {
    if (!favoritesList) return;
    favoritesList.replaceChildren();
    favorites.forEach(product => {
      const card = document.createElement("article");
      card.className = "catalog-item favorite-item";
      card.dataset.catalogCard = "";
      card.dataset.catalogSize = product.size || "No indicada";
      card.dataset.catalogStore = product.store;
      card.dataset.catalogBrand = product.brand;
      card.dataset.catalogPrice = product.price_clp === null
        ? ""
        : String(product.price_clp);
      card.dataset.catalogType = product.type;
      card.dataset.catalogFitLabel = product.fit_label;
      card.dataset.catalogFitBadge = product.fit_badge;
      const media = document.createElement("div");
      media.className = "catalog-product-media";
      const link = document.createElement("a");
      link.className = "catalog-product-link";
      link.href = product.product_url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      const image = document.createElement("img");
      image.className = "catalog-image";
      image.src = product.image_url || "/assets/calce-isotipo.png";
      image.alt = `Imagen referencial de ${product.title}`;
      image.loading = "lazy";
      link.append(image);
      media.append(link, createHeartButton(product));

      const selectionRow = document.createElement("div");
      selectionRow.className = "catalog-card-selection-row";
      const fitBadge = document.createElement("span");
      fitBadge.className = `catalog-fit-badge ${product.fit_badge_class}`;
      fitBadge.textContent = product.fit_badge || "Sin referencia de calce";
      selectionRow.append(fitBadge);

      const info = document.createElement("div");
      info.className = "catalog-item-info";
      const store = document.createElement("span");
      store.className = "catalog-brand";
      store.textContent = [product.store, product.brand, product.type]
        .filter(Boolean)
        .join(" · ");
      const title = document.createElement("h3");
      title.textContent = product.title;
      const size = document.createElement("span");
      size.className = "catalog-product-size";
      size.textContent = `Talla publicada: ${product.size || "No indicada"}`;
      const price = document.createElement("strong");
      price.className = "catalog-price";
      price.textContent = product.price_clp === null
        ? "Precio no disponible"
        : currency.format(product.price_clp);
      const purchaseControls = createPurchaseControls(product);
      const cartButton = createCartButton(product);
      const storeLink = document.createElement("a");
      storeLink.className = "catalog-buy-link";
      storeLink.href = product.product_url;
      storeLink.target = "_blank";
      storeLink.rel = "noopener noreferrer";
      storeLink.textContent = `Ver ficha en ${product.store || "la tienda"}`;
      info.append(store, title);
      if (product.store !== "Paris") info.append(size);
      info.append(price);
      if (purchaseControls) info.append(purchaseControls);
      info.append(cartButton);
      info.append(storeLink);
      card.append(media, selectionRow, info);
      favoritesList.append(card);
    });
    if (favoritesEmpty) favoritesEmpty.hidden = favorites.length > 0;
    window.dispatchEvent(new CustomEvent("calce:catalog-cards-rendered"));
  };

  const saveFavorites = nextFavorites => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(nextFavorites));
    } catch (error) {
      reportStorageError("No se pudieron guardar tus Favoritos en este navegador.", error);
      return false;
    }
    favorites = nextFavorites;
    renderFavorites();
    updateFavoriteButtons();
    return true;
  };

  document.addEventListener("click", event => {
    if (!(event.target instanceof Element)) return;
    const button = event.target.closest("[data-favorite-toggle]");
    if (!button) return;
    event.preventDefault();

    const card = button.closest("[data-catalog-card]");
    const productUrl = button.dataset.productUrl
      || card?.querySelector(".catalog-buy-link")?.href;
    const existingIndex = favorites.findIndex(
      favorite => favorite.product_url === productUrl,
    );
    const product = existingIndex >= 0
      ? favorites[existingIndex]
      : (() => {
        const sourceSizeSelect = card?.querySelector("select[data-catalog-size-choice]");
        const sourceFitBadge = card?.querySelector(".catalog-fit-badge");
        return normalizeProduct({
          product_url: productUrl,
          image_url: card?.querySelector(".catalog-image")?.src || "",
          store: card?.dataset.catalogStore || "",
          brand: card?.dataset.catalogBrand || "",
          title: button.dataset.productTitle
            || card?.querySelector(".catalog-item-info h3")?.textContent?.trim(),
          size: card?.dataset.catalogSize || "",
          type: card?.dataset.catalogType || "",
          fit_label: card?.dataset.catalogFitLabel || "",
          fit_badge: card?.dataset.catalogFitBadge || "",
          fit_badge_class: ["tight", "loose", "partial"].find(
            className => sourceFitBadge?.classList.contains(className),
          ) || "partial",
          available_sizes: sourceSizeSelect
            ? Array.from(sourceSizeSelect.options, option => option.value).filter(Boolean)
            : [],
          out_of_stock_sizes: sourceSizeSelect
            ? Array.from(sourceSizeSelect.options)
              .filter(option => option.value.trim() && option.disabled)
              .map(option => option.value)
            : [],
          price_clp: card?.dataset.catalogPrice
            ? Number(card.dataset.catalogPrice)
            : null,
        });
      })();
    if (!product) {
      setStatus("No se pudo identificar la prenda para guardarla en Favoritos.");
      console.error("No se pudo crear el elemento de Favoritos.", productUrl);
      return;
    }
    const nextFavorites = existingIndex >= 0
      ? favorites.filter(favorite => favorite.product_url !== productUrl)
      : [...favorites, product];
    if (saveFavorites(nextFavorites)) {
      setStatus(existingIndex >= 0
        ? `${product.title} se quitó de Favoritos.`
        : `${product.title} se agregó a Favoritos.`);
    }
  });

  window.addEventListener("calce:catalog-cards-rendered", updateFavoriteButtons);
  window.addEventListener("storage", event => {
    if (event.key !== storageKey) return;
    favorites = readFavorites();
    renderFavorites();
    updateFavoriteButtons();
  });

  renderFavorites();
  updateFavoriteButtons();
})();

document.querySelectorAll(".product-image").forEach(image => {
  image.addEventListener("error", () => {
    const link = image.closest(".product-image-link");
    if (!link) return;

    const placeholder = document.createElement("div");
    placeholder.className = "product-image-placeholder";
    placeholder.setAttribute("role", "img");
    placeholder.setAttribute("aria-label", "Foto de referencia de Vestua no disponible");
    placeholder.textContent = "Foto de referencia no disponible";
    link.replaceWith(placeholder);
  }, { once: true });
});

const startupDialogs = Array.from(document.querySelectorAll("[data-startup-dialog]"));

const showStartupDialog = index => {
  if (index >= startupDialogs.length) return;
  const dialog = startupDialogs[index];
  let dismissTimer;
  let closeTimer;
  let isDismissing = false;
  const dismissDialog = () => {
    if (!dialog.open || isDismissing) return;
    isDismissing = true;
    window.clearTimeout(dismissTimer);
    dialog.classList.add("is-dismissing");
    closeTimer = window.setTimeout(() => {
      dialog.close();
      dialog.classList.remove("is-dismissing");
      showStartupDialog(index + 1);
    }, 700);
  };

  dialog.addEventListener("cancel", event => {
    event.preventDefault();
    dismissDialog();
  }, { once: true });
  dialog.addEventListener("click", event => {
    if (event.target === dialog) dismissDialog();
  }, { once: true });
  dialog.showModal();
  dismissTimer = window.setTimeout(dismissDialog, 2000);
  dialog.addEventListener("close", () => {
    window.clearTimeout(dismissTimer);
    window.clearTimeout(closeTimer);
  }, { once: true });
};

const startupVisitKey = "medidas-startup-dialog-seen";
const navigationType = performance.getEntriesByType("navigation")[0]?.type;
const shouldShowStartupDialogs = (
  sessionStorage.getItem(startupVisitKey) !== "true"
  || navigationType === "reload"
);
if (startupDialogs.length && shouldShowStartupDialogs && !document.getElementById("style-wizard")) {
  sessionStorage.setItem(startupVisitKey, "true");
  showStartupDialog(0);
}

const scrollPositionKey = "medidas-scroll-position";
const savedScrollPosition = sessionStorage.getItem(scrollPositionKey);
if (savedScrollPosition !== null) {
  sessionStorage.removeItem(scrollPositionKey);
  const scrollPosition = Number(savedScrollPosition);
  if (Number.isFinite(scrollPosition)) {
    requestAnimationFrame(() => window.scrollTo(0, scrollPosition));
  }
}

const syncCatalogLinkMeasurements = () => {
  const measurementValues = Array.from(
    document.querySelectorAll('[data-style-wizard-form] .measurement-input[name]'),
    field => [field.name, field.value.trim()],
  );
  document.querySelectorAll('a[href]').forEach(link => {
    const url = new URL(link.href, window.location.href);
    if (
      url.origin !== window.location.origin
      || url.searchParams.get("view") !== "catalog"
    ) return;
    measurementValues.forEach(([name, value]) => {
      if (value) url.searchParams.set(name, value);
      else url.searchParams.delete(name);
    });
    link.href = `${url.pathname}${url.search}${url.hash}`;
  });
};

const syncCatalogMeasurementForm = measurements => {
  const form = document.querySelector("[data-catalog-measurement-form]");
  if (!form) return;
  let changed = false;
  Object.entries(measurements).forEach(([name, value]) => {
    if (typeof value !== "number" || !Number.isFinite(value)) return;
    const field = form.querySelector(`[name="${name}"]`);
    if (field && field.value !== String(value)) {
      field.value = String(value);
      changed = true;
    }
  });
  if (changed) {
    window.dispatchEvent(new Event("calce:catalog-profile-measurements-loaded"));
  }
};

window.addEventListener("calce:catalog-profile-measurements-loaded", () => {
  const params = new URLSearchParams(window.location.search);
  if (params.get("view") !== "try-on") return;
  const form = document.querySelector("[data-catalog-measurement-form]");
  if (!form) return;
  ["bust", "waist", "hip"].forEach(name => {
    const value = form.querySelector(`[name="${name}"]`)?.value.trim();
    if (value) params.set(name, value);
  });
  const nextUrl = `${window.location.pathname}?${params.toString()}${window.location.hash}`;
  const currentUrl = `${window.location.pathname}${window.location.search}${window.location.hash}`;
  if (nextUrl !== currentUrl) window.location.replace(nextUrl);
});

document.querySelectorAll('form[action="/"]').forEach(form => {
  const rememberCheckbox = form.querySelector("#remember-me");
  const measurementFields = Array.from(
    form.querySelectorAll('.measurement-input[name]')
  );
  const isStyleWizardForm = form.matches("[data-style-wizard-form]");
  const rememberedEnabledKey = "medidas-remember-enabled";
  const rememberedValuesKey = "medidas-remember-values";
  const showRememberStatus = message => {
    const status = document.getElementById("remember-status");
    if (status) status.textContent = message;
  };
  const showPhotoRememberStatus = message => {
    const status = document.getElementById("matices-remember-status");
    if (status) status.textContent = message;
  };
  const saveMeasurements = () => {
    localStorage.setItem(rememberedEnabledKey, "true");
    localStorage.setItem(rememberedValuesKey, JSON.stringify(
      Object.fromEntries(measurementFields.map(field => [field.name, field.value])),
    ));
  };

  form.addEventListener("submit", () => {
    if (!isStyleWizardForm) {
      sessionStorage.setItem(scrollPositionKey, String(window.scrollY));
    }
  });
  form.querySelectorAll('input[name], select[name]').forEach(field => {
    field.addEventListener("change", () => {
      if (!isStyleWizardForm) form.requestSubmit();
    });
  });

  measurementFields.forEach(field => {
    field.addEventListener("input", () => {
      syncCatalogLinkMeasurements();
    });
  });

  const accountStatus = document.getElementById("supabase-auth-status");
  if (accountStatus && isStyleWizardForm) {
    const emailInput = document.getElementById("supabase-email");
    const passwordInput = document.getElementById("supabase-password");
    const signUpNameInput = document.getElementById("supabase-name");
    const signUpLastNameInput = document.getElementById("supabase-last-name");
    const confirmPasswordInput = document.getElementById("supabase-password-confirm");
    const passwordToggleButtons = Array.from(
      document.querySelectorAll("[data-password-toggle]"),
    );
    const rememberSessionInput = document.getElementById("supabase-remember-session");
    const rememberSessionRow = document.querySelector("[data-remember-session-row]");
    const rememberPhotoInput = document.getElementById("matices-remember");
    const confirmPasswordLabel = document.querySelector(".supabase-confirm-password");
    const authForm = document.querySelector("[data-supabase-auth-form]");
    const authModeButtons = Array.from(document.querySelectorAll("[data-auth-mode]"));
    const signInButton = document.querySelector("[data-supabase-sign-in]");
    const signUpButton = document.querySelector("[data-supabase-sign-up]");
    const signOutButton = document.querySelector("[data-supabase-sign-out]");
    const profileMenu = document.querySelector("[data-profile-menu]");
    const profileGreeting = document.querySelector("[data-profile-greeting]");
    const profileEmail = document.querySelector("[data-profile-email]");
    const profileEditLink = document.querySelector("[data-profile-edit]");
    const profileAccountLink = document.querySelector("[data-profile-account]");
    const profileFavoritesLink = document.querySelector("[data-profile-favorites]");
    const profilePaymentLink = document.querySelector("[data-profile-payment]");
    const profileAddressLink = document.querySelector("[data-profile-address]");
    const profileAddressForm = document.querySelector("[data-profile-address-form]");
    const profileAddressIdInput = document.querySelector("[data-profile-address-id]");
    const profileAddressSaveButton = document.querySelector("[data-profile-address-save]");
    const profileAddressCancelButton = document.querySelector(
      "[data-profile-address-cancel]",
    );
    const profileAddressList = document.querySelector("[data-profile-address-list]");
    const profileAddressEmptyMessage = document.querySelector(
      "[data-profile-address-empty]",
    );
    const profileAddressStatus = document.querySelector("[data-profile-address-status]");
    const profileAddressFields = {
      address_name: document.getElementById("profile-address-name"),
      street: document.getElementById("profile-address-street"),
      street_number: document.getElementById("profile-address-street-number"),
      dwelling_type: document.getElementById("profile-address-dwelling-type"),
      dwelling_number: document.getElementById("profile-address-dwelling-number"),
      commune: document.getElementById("profile-address-commune"),
      region: document.getElementById("profile-address-region"),
      postal_code: document.getElementById("profile-address-postal-code"),
    };
    const navAccountLinks = document.querySelector(".nav-account-links");
    const profileName = document.querySelector("[data-profile-name]");
    const profileAvatar = document.querySelector("[data-profile-avatar]");
    const profileAvatarPreview = document.querySelector("[data-profile-avatar-preview]");
    const profileAvatarInput = document.getElementById("profile-avatar-input");
    const removeProfileAvatarButton = document.querySelector(
      "[data-remove-profile-avatar]",
    );
    const profileEmailInput = document.getElementById("profile-email");
    const profileFirstNameInput = document.getElementById("profile-first-name");
    const profileLastNameInput = document.getElementById("profile-last-name");
    const profilePhoneInput = document.getElementById("profile-phone");
    const profileDataStatus = document.querySelector("[data-profile-data-status]");
    const saveProfileDataButton = document.querySelector("[data-save-profile-data]");
    const paymentAddButton = document.querySelector("[data-payment-add]");
    const paymentMethodsList = document.querySelector("[data-payment-method-list]");
    const paymentEmptyMessage = document.querySelector("[data-payment-empty]");
    const paymentStatus = document.querySelector("[data-payment-status]");
    const paymentDialog = document.querySelector("[data-payment-dialog]");
    let paymentDialogOpenedFromCheckout = false;
    const paymentForm = document.querySelector("[data-payment-form]");
    const paymentCardNumberInput = document.getElementById("payment-card-number");
    const paymentExpirationInput = document.getElementById("payment-card-expiration");
    const paymentCvvInput = document.getElementById("payment-card-cvv");
    const paymentCardholderInput = document.getElementById("payment-cardholder-name");
    const paymentDetectedBrand = document.querySelector("[data-payment-detected-brand]");
    const paymentPreviewBrand = document.querySelector("[data-payment-preview-brand]");
    const paymentPreviewNumber = document.querySelector("[data-payment-preview-number]");
    const paymentPreviewExpiration = document.querySelector(
      "[data-payment-preview-expiration]",
    );
    const paymentPreviewHolder = document.querySelector(
      "[data-payment-preview-holder]",
    );
    const paymentCancelButton = document.querySelector("[data-payment-cancel]");
    const checkoutForm = document.querySelector("[data-checkout-form]");
    const checkoutPaymentSelect = document.querySelector(
      "[data-checkout-payment-select]",
    );
    const checkoutAddPaymentButton = document.querySelector(
      "[data-checkout-payment-add]",
    );
    const checkoutPaymentHint = document.querySelector(
      "[data-checkout-payment-hint]",
    );
    const checkoutAddressSelect = document.querySelector(
      "[data-checkout-address-select]",
    );
    const checkoutAddressHint = document.querySelector(
      "[data-checkout-address-hint]",
    );
    const checkoutAddressSignInLink = document.querySelector(
      "[data-checkout-address-sign-in]",
    );
    const checkoutAddressManageLink = document.querySelector(
      "[data-checkout-address-manage]",
    );
    const checkoutAddressFields = {
      street: document.getElementById("checkout-street"),
      street_number: document.getElementById("checkout-street-number"),
      dwelling_type: document.getElementById("checkout-dwelling-type"),
      dwelling_number: document.getElementById("checkout-dwelling-number"),
      commune: document.getElementById("checkout-commune"),
      region: document.getElementById("checkout-region"),
      postal_code: document.getElementById("checkout-postal-code"),
    };
    const checkoutSignInLink = document.querySelector("[data-checkout-sign-in]");
    const checkoutManagePaymentsLink = document.querySelector(
      "[data-checkout-manage]",
    );
    const checkoutStatus = document.querySelector("[data-checkout-status]");
    const profileBustInput = document.getElementById("profile-bust");
    const profileWaistInput = document.getElementById("profile-waist");
    const profileHipInput = document.getElementById("profile-hip");
    const profileAvatarFallbacks = Array.from(
      document.querySelectorAll("[data-profile-avatar-fallback]"),
    );
    const accountLinks = Array.from(document.querySelectorAll("[data-open-account]"));
    const supabaseUrl = document.querySelector('meta[name="supabase-url"]')?.content;
    const supabaseKey = document.querySelector('meta[name="supabase-publishable-key"]')?.content;
    let supabaseClient;
    window.calceGetAccessToken = async () => {
      if (!supabaseClient) return null;
      const { data, error } = await supabaseClient.auth.getSession();
      if (error) throw error;
      return data.session?.access_token ?? null;
    };
    let signedInUser;
    let activeUserId;
    let profileLoadedUserId;
    let savedAddresses = [];
    let savedAddressesLoadedUserId;
    let savedAddressesLoadError = false;
    let checkoutAddressEdited = false;
    let checkoutAutoFilledAddressId = null;
    const isDedicatedAccountView =
      new URLSearchParams(window.location.search).get("view") === "account";
    let inlineAccountFormVisible = false;
    const updateNavAccountLinks = () => {
      if (navAccountLinks) {
        navAccountLinks.hidden = Boolean(signedInUser)
          || isDedicatedAccountView
          || inlineAccountFormVisible;
      }
    };
    window.addEventListener("calce:open-account", () => {
      inlineAccountFormVisible = true;
      updateNavAccountLinks();
    });
    window.addEventListener("calce:close-account", () => {
      inlineAccountFormVisible = false;
      updateNavAccountLinks();
    });
    const paymentBrands = new Set([
      "Visa", "Mastercard", "American Express", "Discover",
      "Diners Club", "JCB", "UnionPay", "Otra",
    ]);
    const paymentMethodsStorageKey = userId => `calce-payment-methods:${userId}`;
    const detectPaymentBrand = digits => {
      if (!digits) return "";
      const firstTwo = Number(digits.slice(0, 2));
      const firstFour = Number(digits.slice(0, 4));
      const firstSix = Number(digits.slice(0, 6));
      if (digits.startsWith("4")) return "Visa";
      if (
        (firstTwo >= 51 && firstTwo <= 55)
        || (digits.length >= 4 && firstFour >= 2221 && firstFour <= 2720)
      ) {
        return "Mastercard";
      }
      if (
        /^(6011|65|64[4-9])/.test(digits)
        || (digits.length >= 6 && firstSix >= 622126 && firstSix <= 622925)
      ) {
        return "Discover";
      }
      if (digits.length >= 4 && firstFour >= 3528 && firstFour <= 3589) {
        return "JCB";
      }
      if (/^(30[0-5]|36|38|39)/.test(digits)) return "Diners Club";
      if (digits.startsWith("62")) return "UnionPay";
      return "Otra";
    };
    const isValidPaymentMethod = method => {
      const cardholderName = method?.cardholderName ?? method?.label;
      return (
        method
        && typeof method.id === "string"
        && method.id.length > 0
        && typeof cardholderName === "string"
        && cardholderName.trim().length > 0
        && cardholderName.length <= 80
        && paymentBrands.has(method.brand)
        && typeof method.lastFour === "string"
        && /^\d{4}$/.test(method.lastFour)
        && typeof method.isDefault === "boolean"
      );
    };
    const readPaymentMethods = user => {
      if (!user?.id) return [];
      const savedMethods = localStorage.getItem(paymentMethodsStorageKey(user.id));
      if (!savedMethods) return [];
      let methods;
      try {
        methods = JSON.parse(savedMethods);
      } catch (error) {
        throw new Error("Los métodos de demostración guardados tienen un formato inválido.", {
          cause: error,
        });
      }
      if (!Array.isArray(methods) || methods.some(method => !isValidPaymentMethod(method))) {
        throw new Error("Los métodos de demostración guardados tienen datos inválidos.");
      }
      if (methods.length && methods.filter(method => method.isDefault).length !== 1) {
        throw new Error("Debe haber exactamente un método predeterminado.");
      }
      return methods;
    };
    const renderCheckoutPaymentMethods = (user, preferredMethodId = "") => {
      if (checkoutAddPaymentButton) {
        checkoutAddPaymentButton.disabled = !user?.id;
      }
      if (!checkoutPaymentSelect) return;
      checkoutPaymentSelect.replaceChildren();
      const emptyOption = document.createElement("option");
      emptyOption.value = "";
      emptyOption.textContent = user?.id
        ? "No hay tarjetas guardadas"
        : "Inicia sesión para ver tarjetas guardadas";
      checkoutPaymentSelect.append(emptyOption);
      checkoutPaymentSelect.disabled = true;
      if (checkoutPaymentHint) checkoutPaymentHint.textContent = "";
      if (checkoutSignInLink) checkoutSignInLink.hidden = Boolean(user?.id);
      if (checkoutManagePaymentsLink) checkoutManagePaymentsLink.hidden = true;
      if (!user?.id) {
        if (checkoutPaymentHint) {
          checkoutPaymentHint.textContent =
            "Inicia sesión para seleccionar una tarjeta guardada en Forma de Pago.";
        }
        return;
      }
      try {
        const methods = readPaymentMethods(user);
        if (!methods.length) {
          if (checkoutPaymentHint) {
            checkoutPaymentHint.textContent =
              "No hay tarjetas guardadas. Añade una aquí o desde Forma de Pago.";
          }
          if (checkoutManagePaymentsLink) checkoutManagePaymentsLink.hidden = false;
          return;
        }
        emptyOption.textContent = "Selecciona una tarjeta";
        methods.forEach(method => {
          const option = document.createElement("option");
          option.value = method.id;
          option.textContent =
            `${method.brand} ···· ${method.lastFour} — ${method.cardholderName ?? method.label}` +
            (method.isDefault ? " (Predeterminada)" : "");
          checkoutPaymentSelect.append(option);
        });
        checkoutPaymentSelect.disabled = false;
        checkoutPaymentSelect.value =
          methods.find(method => method.id === preferredMethodId)?.id
          || methods.find(method => method.isDefault)?.id
          || "";
        if (checkoutPaymentHint) {
          checkoutPaymentHint.textContent =
            "Solo se muestra la marca, los últimos cuatro dígitos y el nombre de la tarjeta.";
        }
      } catch (error) {
        emptyOption.textContent = "No se pudieron cargar las tarjetas";
        if (checkoutPaymentHint) {
          checkoutPaymentHint.textContent =
            "No se pudieron cargar los métodos de pago guardados en este navegador.";
        }
        console.error("No se pudieron cargar las tarjetas para el checkout.", error);
      }
    };
    const fillCheckoutAddress = address => {
      checkoutAutoFilledAddressId = address?.id || null;
      Object.entries(checkoutAddressFields).forEach(([key, input]) => {
        if (input) input.value = address?.[key] || "";
      });
    };
    const renderCheckoutAddresses = user => {
      if (!checkoutAddressSelect) return;
      const selectedId = checkoutAddressSelect.value;
      checkoutAddressSelect.replaceChildren();
      const emptyOption = document.createElement("option");
      emptyOption.value = "";
      if (!user?.id) {
        emptyOption.textContent = "Inicia sesión para ver direcciones guardadas";
        checkoutAddressSelect.disabled = true;
        if (checkoutAddressHint) {
          checkoutAddressHint.textContent =
            "También puedes completar la dirección manualmente.";
        }
        if (checkoutAddressSignInLink) checkoutAddressSignInLink.hidden = false;
        if (checkoutAddressManageLink) checkoutAddressManageLink.hidden = true;
        checkoutAddressSelect.append(emptyOption);
        return;
      }
      if (checkoutAddressSignInLink) checkoutAddressSignInLink.hidden = true;
      if (checkoutAddressManageLink) checkoutAddressManageLink.hidden = false;
      if (savedAddressesLoadedUserId !== user.id) {
        emptyOption.textContent = "Cargando direcciones…";
        checkoutAddressSelect.disabled = true;
        checkoutAddressSelect.append(emptyOption);
        if (checkoutAddressHint) {
          checkoutAddressHint.textContent = "Cargando tus direcciones guardadas.";
        }
        return;
      }
      if (savedAddressesLoadError) {
        emptyOption.textContent = "No se pudieron cargar las direcciones";
        checkoutAddressSelect.disabled = true;
        checkoutAddressSelect.append(emptyOption);
        if (checkoutAddressHint) {
          checkoutAddressHint.textContent =
            "No se pudieron cargar tus direcciones guardadas. Puedes completar la dirección manualmente.";
        }
        return;
      }
      emptyOption.textContent = "Ingresa una dirección nueva";
      checkoutAddressSelect.append(emptyOption);
      checkoutAddressSelect.disabled = false;
      if (!savedAddresses.length) {
        if (checkoutAddressHint) {
          checkoutAddressHint.textContent =
            "Aún no tienes direcciones guardadas. Puedes completarla aquí o guardarla desde Mi Perfil.";
        }
        return;
      }
      savedAddresses.forEach(address => {
        const option = document.createElement("option");
        option.value = address.id;
        option.textContent =
          `${address.address_name} — ${address.street} ${address.street_number}, ` +
          `${address.commune}`;
        checkoutAddressSelect.append(option);
      });
      const selectedAddress = savedAddresses.find(address => address.id === selectedId)
        || (!checkoutAddressEdited ? savedAddresses[0] : null);
      if (selectedAddress) {
        checkoutAddressSelect.value = selectedAddress.id;
        if (!checkoutAddressEdited) fillCheckoutAddress(selectedAddress);
      } else {
        checkoutAddressSelect.value = "";
      }
      if (checkoutAddressHint) {
        checkoutAddressHint.textContent =
          "Elige una dirección guardada o completa los campos manualmente.";
      }
    };
    const renderProfileAddresses = user => {
      if (!profileAddressList) return;
      profileAddressList.replaceChildren();
      if (profileAddressEmptyMessage) {
        profileAddressEmptyMessage.textContent = user?.id
          ? "Aún no has guardado direcciones."
          : "Inicia sesión para guardar direcciones de envío.";
        profileAddressEmptyMessage.hidden = Boolean(
          user?.id
          && (
            savedAddressesLoadedUserId !== user.id
            || savedAddressesLoadError
            || savedAddresses.length
          ),
        );
      }
      savedAddresses.forEach(address => {
        const item = document.createElement("li");
        item.className = "profile-address-item";
        const details = document.createElement("div");
        details.className = "profile-address-details";
        const name = document.createElement("strong");
        name.textContent = address.address_name;
        const summary = document.createElement("span");
        summary.textContent =
          `${address.street} ${address.street_number}, ${address.dwelling_type} ` +
          `${address.dwelling_number}, ${address.commune}, ${address.region}, ` +
          `${address.postal_code}`;
        details.append(name, summary);
        const actions = document.createElement("div");
        actions.className = "profile-address-item-actions";
        [["edit", "Editar"], ["delete", "Eliminar"]].forEach(([action, label]) => {
          const button = document.createElement("button");
          button.type = "button";
          button.dataset.profileAddressAction = action;
          button.dataset.addressId = address.id;
          button.setAttribute(
            "aria-label",
            `${label} dirección ${address.address_name}`,
          );
          button.textContent = label;
          actions.append(button);
        });
        item.append(details, actions);
        profileAddressList.append(item);
      });
    };
    const loadSavedAddresses = async user => {
      const { data, error } = await supabaseClient
        .from("user_addresses")
        .select(
          "id, address_name, street, street_number, dwelling_type, dwelling_number, commune, region, postal_code, created_at",
        )
        .eq("user_id", user.id)
        .order("created_at", { ascending: false });
      if (signedInUser?.id !== user.id) return;
      if (error) throw error;
      if (!Array.isArray(data)) {
        throw new Error("Supabase devolvió una lista de direcciones inválida.");
      }
      savedAddresses = data;
      savedAddressesLoadedUserId = user.id;
      savedAddressesLoadError = false;
      renderProfileAddresses(user);
      renderCheckoutAddresses(user);
      if (profileAddressStatus) profileAddressStatus.textContent = "";
    };
    const resetProfileAddressForm = () => {
      profileAddressForm?.reset();
      if (profileAddressIdInput) profileAddressIdInput.value = "";
      if (profileAddressSaveButton) {
        profileAddressSaveButton.textContent = "Guardar dirección";
      }
      if (profileAddressCancelButton) profileAddressCancelButton.hidden = true;
    };
    const saveProfileAddress = async event => {
      event.preventDefault();
      if (!signedInUser?.id || !supabaseClient) {
        if (profileAddressStatus) {
          profileAddressStatus.textContent = "Inicia sesión para guardar una dirección.";
        }
        return;
      }
      if (!profileAddressForm.reportValidity()) return;
      const address = Object.fromEntries(
        Object.entries(profileAddressFields).map(([key, input]) => [
          key,
          input.value.trim().replace(/\s+/g, " "),
        ]),
      );
      if (Object.values(address).some(value => !value)) {
        if (profileAddressStatus) {
          profileAddressStatus.textContent = "Completa todos los campos de la dirección.";
        }
        return;
      }
      const addressId = profileAddressIdInput?.value;
      profileAddressSaveButton.disabled = true;
      try {
        const result = addressId
          ? await supabaseClient.from("user_addresses")
            .update(address)
            .eq("id", addressId)
            .eq("user_id", signedInUser.id)
          : await supabaseClient.from("user_addresses")
            .insert({ ...address, user_id: signedInUser.id });
        if (result.error) throw result.error;
        resetProfileAddressForm();
        try {
          await loadSavedAddresses(signedInUser);
          if (profileAddressStatus) {
            profileAddressStatus.textContent = addressId
              ? "Dirección actualizada."
              : "Dirección guardada.";
          }
        } catch (error) {
          if (profileAddressStatus) {
            profileAddressStatus.textContent =
              "La dirección se guardó, pero no se pudo actualizar la lista.";
          }
          console.error("No se pudo actualizar la lista de direcciones.", error);
        }
      } catch (error) {
        if (profileAddressStatus) {
          profileAddressStatus.textContent =
            `No se pudo guardar la dirección: ${error.message}`;
        }
        console.error("No se pudo guardar la dirección de envío.", error);
      } finally {
        profileAddressSaveButton.disabled = !signedInUser;
      }
    };
    profileAddressForm?.addEventListener("submit", saveProfileAddress);
    profileAddressCancelButton?.addEventListener("click", () => {
      resetProfileAddressForm();
      if (profileAddressStatus) profileAddressStatus.textContent = "";
    });
    profileAddressList?.addEventListener("click", async event => {
      const button = event.target.closest("[data-profile-address-action]");
      if (!button || !signedInUser?.id) return;
      const address = savedAddresses.find(item => item.id === button.dataset.addressId);
      if (!address) return;
      if (button.dataset.profileAddressAction === "edit") {
        Object.entries(profileAddressFields).forEach(([key, input]) => {
          input.value = address[key] || "";
        });
        profileAddressIdInput.value = address.id;
        profileAddressSaveButton.textContent = "Actualizar dirección";
        profileAddressCancelButton.hidden = false;
        if (profileAddressStatus) {
          profileAddressStatus.textContent = `Editando “${address.address_name}”.`;
        }
        profileAddressFields.address_name.focus();
        return;
      }
      if (button.dataset.profileAddressAction !== "delete") return;
      if (!window.confirm(`¿Eliminar la dirección “${address.address_name}”?`)) return;
      button.disabled = true;
      try {
        const { error } = await supabaseClient
          .from("user_addresses")
          .delete()
          .eq("id", address.id)
          .eq("user_id", signedInUser.id);
        if (error) throw error;
        if (profileAddressIdInput.value === address.id) resetProfileAddressForm();
        try {
          await loadSavedAddresses(signedInUser);
          if (profileAddressStatus) {
            profileAddressStatus.textContent = "Dirección eliminada.";
          }
        } catch (error) {
          if (profileAddressStatus) {
            profileAddressStatus.textContent =
              "La dirección se eliminó, pero no se pudo actualizar la lista.";
          }
          console.error("No se pudo actualizar la lista de direcciones.", error);
        }
      } catch (error) {
        if (profileAddressStatus) {
          profileAddressStatus.textContent =
            `No se pudo eliminar la dirección: ${error.message}`;
        }
        console.error("No se pudo eliminar la dirección de envío.", error);
      } finally {
        button.disabled = false;
      }
    });
    checkoutAddressSelect?.addEventListener("change", () => {
      const address = savedAddresses.find(
        item => item.id === checkoutAddressSelect.value,
      );
      if (address) {
        checkoutAddressEdited = false;
        fillCheckoutAddress(address);
      } else {
        checkoutAddressEdited = true;
        fillCheckoutAddress(null);
      }
    });
    Object.values(checkoutAddressFields).forEach(input => {
      input?.addEventListener("input", () => {
        checkoutAddressEdited = true;
        checkoutAutoFilledAddressId = null;
        if (checkoutAddressSelect?.value) checkoutAddressSelect.value = "";
      });
    });
    renderCheckoutPaymentMethods(null);
    renderCheckoutAddresses(null);
    const savePaymentMethods = (user, methods) => {
      if (!user?.id) throw new Error("Inicia sesión para administrar tus métodos locales.");
      localStorage.setItem(
        paymentMethodsStorageKey(user.id),
        JSON.stringify(methods),
      );
    };
    const formatPaymentCardNumberInput = input => {
      const caretPosition = input.selectionStart ?? input.value.length;
      const digitsBeforeCaret = input.value
        .slice(0, caretPosition)
        .replace(/\D/g, "")
        .length;
      const digits = input.value.replace(/\D/g, "").slice(0, 16);
      input.value = digits.replace(/(\d{4})(?=\d)/g, "$1 ");
      if (document.activeElement === input) {
        const newPosition = digitsBeforeCaret
          ? digitsBeforeCaret + Math.floor((digitsBeforeCaret - 1) / 4)
          : 0;
        input.setSelectionRange(newPosition, newPosition);
      }
    };
    const formatPaymentExpirationInput = input => {
      const caretPosition = input.selectionStart ?? input.value.length;
      const digitsBeforeCaret = input.value
        .slice(0, caretPosition)
        .replace(/\D/g, "")
        .length;
      const digits = input.value.replace(/\D/g, "").slice(0, 4);
      input.value = digits.length > 2
        ? `${digits.slice(0, 2)}/${digits.slice(2)}`
        : digits;
      if (document.activeElement === input) {
        const separatorPosition = digitsBeforeCaret > 2 ? 1 : 0;
        const newPosition = Math.min(
          input.value.length,
          digitsBeforeCaret + separatorPosition,
        );
        input.setSelectionRange(newPosition, newPosition);
      }
    };
    const isValidPaymentExpiration = value => {
      const match = /^(0[1-9]|1[0-2])\/(\d{2})$/.exec(value);
      if (!match) return false;
      const month = Number(match[1]);
      const year = 2000 + Number(match[2]);
      const now = new Date();
      return year > now.getFullYear()
        || (year === now.getFullYear() && month >= now.getMonth() + 1);
    };
    const updatePaymentCardPreview = () => {
      const digits = paymentCardNumberInput?.value.replace(/\D/g, "").slice(0, 16) || "";
      const brand = detectPaymentBrand(digits);
      if (paymentDetectedBrand) {
        paymentDetectedBrand.textContent = brand || "Se detecta al ingresar el número";
      }
      if (paymentPreviewBrand) paymentPreviewBrand.textContent = brand || "Tarjeta";
      if (paymentPreviewNumber) {
        const lastFour = digits.slice(-4).padStart(4, "*");
        paymentPreviewNumber.textContent = `**** **** **** ${lastFour}`;
      }
      if (paymentPreviewExpiration) {
        paymentPreviewExpiration.textContent = paymentExpirationInput?.value || "MM/AA";
      }
      if (paymentPreviewHolder) {
        paymentPreviewHolder.textContent = paymentCardholderInput?.value.trim().toUpperCase()
          || "NOMBRE EN LA TARJETA";
      }
      if (paymentCardNumberInput) {
        paymentCardNumberInput.setCustomValidity(
          !digits || digits.length === 16
            ? ""
            : "El número de tarjeta debe tener 16 dígitos.",
        );
      }
      if (paymentExpirationInput) {
        paymentExpirationInput.setCustomValidity(
          !paymentExpirationInput.value || isValidPaymentExpiration(paymentExpirationInput.value)
            ? ""
            : "Ingresa un mes y año vigentes en formato MM/AA.",
        );
      }
      if (paymentCvvInput) {
        paymentCvvInput.setCustomValidity(
          !paymentCvvInput.value || /^\d{3}$/.test(paymentCvvInput.value)
            ? ""
            : "El código de seguridad debe tener 3 dígitos.",
        );
      }
      if (paymentCardholderInput) {
        paymentCardholderInput.setCustomValidity(
          paymentCardholderInput.value.trim()
            ? ""
            : "Escribe el nombre en la tarjeta.",
        );
      }
    };
    const clearPaymentForm = () => {
      paymentForm?.reset();
      updatePaymentCardPreview();
    };
    paymentDialog?.addEventListener("close", () => {
      clearPaymentForm();
      paymentDialogOpenedFromCheckout = false;
    });
    paymentCardNumberInput?.addEventListener("input", () => {
      formatPaymentCardNumberInput(paymentCardNumberInput);
      updatePaymentCardPreview();
    });
    paymentExpirationInput?.addEventListener("input", () => {
      formatPaymentExpirationInput(paymentExpirationInput);
      updatePaymentCardPreview();
    });
    paymentCvvInput?.addEventListener("input", () => {
      paymentCvvInput.value = paymentCvvInput.value.replace(/\D/g, "").slice(0, 3);
      updatePaymentCardPreview();
    });
    paymentCardholderInput?.addEventListener("input", updatePaymentCardPreview);
    updatePaymentCardPreview();
    let latestSelectedPhoto;
    let pendingPhotoRemember;
    let rememberedPhotoPath;
    let profilePhotoSyncQueue = Promise.resolve();
    let cloudSaveTimer;
    const profilePhotoBucket = "user-profile-photos";
    const profilePhotoPath = user => `${user.id}/remembered-photo`;
    const profileAvatarPath = user => `${user.id}/avatar`;
    let profileAvatarPathValue;
    let profileAvatarUrl;
    const renderProfileAvatar = source => {
      [profileAvatar, profileAvatarPreview].forEach(image => {
        image.hidden = !source;
        if (source) image.src = source;
        else image.removeAttribute("src");
      });
      profileAvatarFallbacks.forEach(fallback => {
        fallback.hidden = Boolean(source);
      });
      if (removeProfileAvatarButton) {
        removeProfileAvatarButton.hidden = !source;
      }
    };
    let savedProfileFirstName = "";
    let savedProfileLastName = "";
    const profileFields = [
      profileFirstNameInput, profileLastNameInput,
      profilePhoneInput, profileBustInput, profileWaistInput, profileHipInput,
    ].filter(Boolean);
    const authReturnViews = [
      "storefront", "home", "catalog", "cart", "checkout", "try-on",
      "profile", "info", "favorites",
    ];
    const authQuery = new URLSearchParams(window.location.search);
    const requestedReturnView = authQuery.get("return_view");
    let authReturnView = authReturnViews.includes(requestedReturnView)
      ? requestedReturnView
      : "storefront";
    const safeAuthReturnUrl = value => {
      if (!value) return "";
      try {
        const target = new URL(value, window.location.origin);
        const targetView = target.searchParams.get("view") || "storefront";
        if (
          target.origin !== window.location.origin
          || target.pathname !== "/"
          || !authReturnViews.includes(targetView)
        ) return "";
        return `${target.pathname}${target.search}${target.hash}`;
      } catch (error) {
        if (!(error instanceof TypeError)) throw error;
        return "";
      }
    };
    let authReturnUrl = safeAuthReturnUrl(authQuery.get("return_to"))
      || `/?view=${authReturnView}`;
    let authMode = new URLSearchParams(window.location.search).get("auth_mode") === "sign-up"
      ? "sign-up"
      : "sign-in";

    const showAccountStatus = message => {
      accountStatus.textContent = message;
    };
    const setPasswordVisibility = (input, button, visible) => {
      input.type = visible ? "text" : "password";
      button.textContent = visible ? "Ocultar" : "Mostrar";
      button.setAttribute(
        "aria-label",
        `${visible ? "Ocultar" : "Mostrar"} contraseña`,
      );
      button.setAttribute("aria-pressed", String(visible));
    };
    passwordToggleButtons.forEach(button => {
      const input = document.getElementById(button.dataset.passwordToggle);
      if (!input) {
        console.error("No se encontró el campo de contraseña asociado al control.");
        button.disabled = true;
        return;
      }
      button.addEventListener("click", () => {
        setPasswordVisibility(input, button, input.type === "password");
      });
    });
    const updateProfileGreeting = (firstName, lastName) => {
      if (!profileGreeting) return;
      const fullName = [firstName, lastName]
        .filter(value => typeof value === "string")
        .map(value => value.trim())
        .filter(Boolean)
        .join(" ");
      profileGreeting.textContent = fullName ? `Bienvenido\n${fullName}` : "Bienvenido";
    };
    const renderPaymentMethods = user => {
      if (!paymentMethodsList) return;
      paymentMethodsList.replaceChildren();
      if (paymentStatus) paymentStatus.textContent = "";
      if (!user?.id) {
        if (paymentAddButton) paymentAddButton.disabled = true;
        if (paymentEmptyMessage) {
          paymentEmptyMessage.hidden = false;
          paymentEmptyMessage.textContent = "Inicia sesión para ver los métodos guardados en este navegador.";
        }
        return;
      }
      if (paymentAddButton) paymentAddButton.disabled = false;
      try {
        const methods = readPaymentMethods(user);
        if (paymentEmptyMessage) {
          paymentEmptyMessage.hidden = methods.length > 0;
          paymentEmptyMessage.textContent = "Aún no has añadido tarjetas.";
        }
        methods.forEach(method => {
          const item = document.createElement("li");
          item.className = "profile-payment-method";
          const details = document.createElement("div");
          details.className = "profile-payment-method-details";
          const brand = document.createElement("span");
          brand.className = "profile-payment-brand";
          brand.textContent = method.brand;
          const card = document.createElement("strong");
          card.className = "profile-payment-card-number";
          card.textContent = `**** **** **** ${method.lastFour}`;
          const cardholder = document.createElement("span");
          cardholder.className = "profile-payment-cardholder";
          cardholder.textContent = method.cardholderName ?? method.label;
          details.append(brand, card, cardholder);
          if (method.isDefault) {
            const defaultLabel = document.createElement("span");
            defaultLabel.className = "profile-payment-default";
            defaultLabel.textContent = "Predeterminada";
            details.append(defaultLabel);
          }
          const actions = document.createElement("div");
          actions.className = "profile-payment-method-actions";
          if (!method.isDefault) {
            const defaultButton = document.createElement("button");
            defaultButton.className = "matices-button";
            defaultButton.type = "button";
            defaultButton.dataset.paymentAction = "default";
            defaultButton.dataset.paymentMethodId = method.id;
            defaultButton.textContent = "Seleccionar como predeterminada";
            actions.append(defaultButton);
          }
          const removeButton = document.createElement("button");
          removeButton.className = "matices-button";
          removeButton.type = "button";
          removeButton.dataset.paymentAction = "remove";
          removeButton.dataset.paymentMethodId = method.id;
          removeButton.textContent = "Eliminar";
          removeButton.setAttribute(
            "aria-label",
            `Eliminar ${method.brand} terminada en ${method.lastFour}`,
          );
          actions.append(removeButton);
          item.append(details, actions);
          paymentMethodsList.append(item);
        });
      } catch (error) {
        if (paymentEmptyMessage) paymentEmptyMessage.hidden = true;
        if (paymentStatus) {
          paymentStatus.textContent = "No se pudieron cargar los métodos guardados en este navegador.";
        }
        console.error("No se pudieron cargar los métodos de pago locales.", error);
      }
    };
    const openPaymentDialog = openedFromCheckout => {
      if (!signedInUser?.id || !paymentDialog || !paymentForm) {
        const status = openedFromCheckout ? checkoutPaymentHint : paymentStatus;
        if (status) status.textContent = "Inicia sesión para administrar métodos locales.";
        return;
      }
      paymentDialogOpenedFromCheckout = openedFromCheckout;
      const status = openedFromCheckout ? checkoutPaymentHint : paymentStatus;
      if (status) status.textContent = "";
      clearPaymentForm();
      paymentDialog.showModal();
      paymentCardNumberInput?.focus();
    };
    paymentAddButton?.addEventListener("click", () => {
      openPaymentDialog(false);
    });
    checkoutAddPaymentButton?.addEventListener("click", () => {
      openPaymentDialog(true);
    });
    paymentCancelButton?.addEventListener("click", () => paymentDialog?.close());
    paymentForm?.addEventListener("submit", event => {
      event.preventDefault();
      const openedFromCheckout = paymentDialogOpenedFromCheckout;
      const status = openedFromCheckout ? checkoutPaymentHint : paymentStatus;
      if (!signedInUser?.id) {
        if (status) status.textContent = "Inicia sesión para guardar métodos locales.";
        if (paymentDialog?.open) paymentDialog.close();
        else clearPaymentForm();
        return;
      }
      updatePaymentCardPreview();
      if (!paymentForm.reportValidity()) return;
      const cardNumber = paymentCardNumberInput?.value.replace(/\D/g, "") || "";
      const cardholderName = paymentCardholderInput?.value.trim().replace(/\s+/g, " ") || "";
      const brand = detectPaymentBrand(cardNumber);
      if (cardNumber.length !== 16 || !paymentBrands.has(brand)) {
        paymentForm.reportValidity();
        return;
      }
      try {
        const methods = readPaymentMethods(signedInUser);
        const paymentMethodId = crypto.randomUUID();
        methods.push({
          id: paymentMethodId,
          brand,
          lastFour: cardNumber.slice(-4),
          cardholderName,
          isDefault: methods.length === 0,
        });
        savePaymentMethods(signedInUser, methods);
        renderPaymentMethods(signedInUser);
        renderCheckoutPaymentMethods(
          signedInUser,
          openedFromCheckout ? paymentMethodId : "",
        );
        if (paymentDialog?.open) paymentDialog.close();
        else clearPaymentForm();
        if (status) {
          status.textContent =
            "Tarjeta de demostración guardada: solo se conservan la marca, el nombre y los últimos cuatro dígitos.";
        }
      } catch (error) {
        if (status) status.textContent = `No se pudo guardar el método local: ${error.message}`;
        console.error("No se pudo guardar el método de pago local.", error);
        if (paymentDialog?.open) paymentDialog.close();
        else clearPaymentForm();
      }
    });
    paymentMethodsList?.addEventListener("click", event => {
      const target = event.target instanceof Element
        ? event.target.closest("[data-payment-action]")
        : null;
      if (!target || !paymentMethodsList.contains(target) || !signedInUser?.id) return;
      const methodId = target.dataset.paymentMethodId;
      const action = target.dataset.paymentAction;
      try {
        const methods = readPaymentMethods(signedInUser);
        const selectedMethod = methods.find(method => method.id === methodId);
        if (!selectedMethod) throw new Error("No se encontró el método seleccionado.");
        if (action === "remove") {
          if (!window.confirm(`¿Eliminar ${selectedMethod.brand} terminada en ${selectedMethod.lastFour}?`)) {
            return;
          }
          const remainingMethods = methods.filter(method => method.id !== methodId);
          if (selectedMethod.isDefault && remainingMethods.length > 0) {
            remainingMethods[0].isDefault = true;
          }
          savePaymentMethods(signedInUser, remainingMethods);
          renderPaymentMethods(signedInUser);
          renderCheckoutPaymentMethods(signedInUser);
          if (paymentStatus) paymentStatus.textContent = "Método de demostración eliminado.";
          return;
        }
        if (action !== "default") return;
        savePaymentMethods(
          signedInUser,
          methods.map(method => ({ ...method, isDefault: method.id === methodId })),
        );
        renderPaymentMethods(signedInUser);
        renderCheckoutPaymentMethods(signedInUser);
        if (paymentStatus) paymentStatus.textContent = "Método predeterminado actualizado.";
      } catch (error) {
        if (paymentStatus) paymentStatus.textContent = `No se pudo actualizar el método local: ${error.message}`;
        console.error("No se pudo actualizar el método de pago local.", error);
      }
    });
    checkoutForm?.addEventListener("submit", event => {
      event.preventDefault();
      if (!checkoutForm.reportValidity()) return;
      if (!signedInUser?.id) {
        if (checkoutStatus) {
          checkoutStatus.textContent =
            "Inicia sesión para seleccionar una tarjeta guardada.";
        }
        return;
      }
      try {
        const methods = readPaymentMethods(signedInUser);
        const selectedMethod = methods.find(
          method => method.id === checkoutPaymentSelect?.value,
        );
        if (!selectedMethod) {
          if (checkoutStatus) {
            checkoutStatus.textContent =
              "Selecciona una tarjeta guardada antes de continuar.";
          }
          checkoutPaymentSelect?.focus();
          return;
        }
        if (checkoutStatus) {
          checkoutStatus.textContent =
            `Pedido de demostración listo con ${selectedMethod.brand} terminada en ` +
            `${selectedMethod.lastFour}. No se realizó ningún cobro ni se creó una orden.`;
        }
      } catch (error) {
        if (checkoutStatus) {
          checkoutStatus.textContent =
            "No se pudo validar la tarjeta guardada en este navegador.";
        }
        console.error("No se pudo validar el método de pago del checkout.", error);
      }
    });
    const setAuthControls = user => {
      window.calceAuthenticated = Boolean(user);
      authForm.hidden = Boolean(user);
      profileMenu.hidden = !user;
      profileGreeting.hidden = !user;
      signOutButton.hidden = !user;
      profileEditLink.hidden = !user;
      profileAccountLink.hidden = !user;
      if (profileFavoritesLink) profileFavoritesLink.hidden = !user;
      profilePaymentLink.hidden = !user;
      if (profileAddressLink) profileAddressLink.hidden = !user;
      renderPaymentMethods(user);
      renderCheckoutPaymentMethods(user);
      if (!user) {
        savedAddresses = [];
        savedAddressesLoadedUserId = null;
        savedAddressesLoadError = false;
        resetProfileAddressForm();
        if (profileAddressStatus) profileAddressStatus.textContent = "";
      } else if (profileAddressStatus) {
        profileAddressStatus.textContent = "Cargando direcciones…";
      }
      profileAddressForm?.querySelectorAll("input, select, button").forEach(control => {
        control.disabled = !user;
      });
      renderProfileAddresses(user);
      renderCheckoutAddresses(user);
      profileEmail.hidden = !user;
      profileEmail.textContent = user?.email || "Cuenta activa";
      updateNavAccountLinks();
      profileFields.forEach(field => { field.disabled = !user; });
      if (rememberCheckbox) rememberCheckbox.disabled = !user;
      if (rememberPhotoInput) rememberPhotoInput.disabled = !user;
      profileName.textContent = user?.user_metadata?.first_name
        || user?.email || "Mi Perfil";
      updateProfileGreeting(
        user?.user_metadata?.first_name,
        user?.user_metadata?.last_name,
      );
      if (profileEmailInput) {
        profileEmailInput.disabled = true;
        profileEmailInput.value = user?.email || "";
      }
      if (saveProfileDataButton) saveProfileDataButton.disabled = !user;
      if (!user) {
        profileAvatarPathValue = null;
        if (profileAvatarUrl) URL.revokeObjectURL(profileAvatarUrl);
        profileAvatarUrl = null;
        renderProfileAvatar(null);
        profileFields.forEach(field => { field.value = ""; });
        if (profileEmailInput) profileEmailInput.value = "";
        profileName.textContent = "Mi Perfil";
      }
      accountLinks.forEach(link => {
        link.hidden = Boolean(user);
      });
      emailInput.disabled = Boolean(user);
      passwordInput.disabled = Boolean(user);
      confirmPasswordInput.disabled = Boolean(user);
      passwordToggleButtons.forEach(button => {
        const input = document.getElementById(button.dataset.passwordToggle);
        if (input) setPasswordVisibility(input, button, false);
        button.disabled = Boolean(user);
      });
      rememberSessionInput.disabled = Boolean(user);
      authModeButtons.forEach(button => {
        button.disabled = Boolean(user);
      });
    };
    const redirectUnauthenticatedView = () => {
      const currentUrl = new URLSearchParams(window.location.search);
      const view = currentUrl.get("view");
      if (!["home", "try-on", "profile"].includes(view)) return;
      authReturnView = view;
      authReturnUrl = safeAuthReturnUrl(
        `${window.location.pathname}${window.location.search}${window.location.hash}`,
      ) || `/?view=${view}`;
      const accountQuery = new URLSearchParams({
        view: "account",
        auth_mode: "sign-in",
        return_view: view,
        return_to: authReturnUrl,
      });
      window.location.replace(`/?${accountQuery}`);
    };
    const setAuthMode = mode => {
      authMode = mode;
      const creatingAccount = mode === "sign-up";
      authModeButtons.forEach(button => {
        const isActive = button.dataset.authMode === mode;
        button.classList.toggle("is-active", isActive);
        button.setAttribute("aria-pressed", String(isActive));
      });
      accountLinks.forEach(link => {
        if (link.dataset.openAccount === mode) {
          link.setAttribute("aria-current", "page");
        } else {
          link.removeAttribute("aria-current");
        }
      });
      confirmPasswordLabel.hidden = !creatingAccount;
      confirmPasswordInput.required = creatingAccount;
      confirmPasswordInput.disabled = !creatingAccount || Boolean(signedInUser);
      document.querySelectorAll("[data-sign-up-only]").forEach(label => {
        label.hidden = !creatingAccount;
        const input = label.querySelector("input");
        if (input) {
          input.disabled = !creatingAccount || Boolean(signedInUser);
          input.required = creatingAccount;
        }
      });
      rememberSessionRow.hidden = creatingAccount;
      signInButton.hidden = creatingAccount;
      signUpButton.hidden = !creatingAccount;
      passwordInput.autocomplete = creatingAccount ? "new-password" : "current-password";
    };
    const authStorage = {
      getItem: async key => {
        const persistentSession = window.localStorage.getItem(key);
        if (persistentSession !== null) {
          rememberSessionInput.checked = true;
          return persistentSession;
        }
        return window.sessionStorage.getItem(key);
      },
      setItem: async (key, value) => {
        const selectedStorage = rememberSessionInput.checked
          ? window.localStorage
          : window.sessionStorage;
        const otherStorage = rememberSessionInput.checked
          ? window.sessionStorage
          : window.localStorage;
        selectedStorage.setItem(key, value);
        otherStorage.removeItem(key);
      },
      removeItem: async key => {
        window.localStorage.removeItem(key);
        window.sessionStorage.removeItem(key);
      },
    };
    const readPalette = () => {
      try {
        const palette = JSON.parse(sessionStorage.getItem("matices-wizard-palette") || "[]");
        return Array.isArray(palette) ? palette : [];
      } catch (error) {
        console.error("No se pudo leer la paleta para sincronizarla.", error);
        return [];
      }
    };
    const saveProfile = async (
      persistMeasurements = false,
      commitProfileName = false,
    ) => {
      if (
        !supabaseClient
        || !signedInUser
        || profileLoadedUserId !== signedInUser.id
      ) return;
      const rememberPhoto = rememberPhotoInput?.checked === true;
      const rememberMeasurements = (
        persistMeasurements || rememberCheckbox?.checked === true || rememberPhoto
      );
      const measurements = Object.fromEntries(measurementFields.map(field => [
        field.name,
        rememberMeasurements && field.value ? Number(field.value) : null,
      ]));
      const phoneDigits = (profilePhoneInput?.value || "").replace(/\D/g, "");
      if (phoneDigits && phoneDigits.length !== 8) {
        throw new Error("Ingresa los 8 dígitos de tu teléfono chileno.");
      }
      const firstName = commitProfileName
        ? profileFirstNameInput?.value.trim() || ""
        : savedProfileFirstName;
      const lastName = commitProfileName
        ? profileLastNameInput?.value.trim() || ""
        : savedProfileLastName;
      const { error } = await supabaseClient
        .from("user_profiles")
        .upsert({
          user_id: signedInUser.id,
          first_name: firstName || null,
          last_name: lastName || null,
          phone: phoneDigits
            ? `+56 9 ${phoneDigits.slice(0, 4)} ${phoneDigits.slice(4)}`
            : null,
          bust: persistMeasurements && profileBustInput?.value
            ? Number(profileBustInput.value)
            : measurements.bust,
          waist: persistMeasurements && profileWaistInput?.value
            ? Number(profileWaistInput.value)
            : measurements.waist,
          hip: persistMeasurements && profileHipInput?.value
            ? Number(profileHipInput.value)
            : measurements.hip,
          remember_measurements: rememberMeasurements,
          remember_photo: rememberPhoto,
          photo_path: rememberPhoto ? rememberedPhotoPath : null,
          avatar_path: profileAvatarPathValue || null,
          color_palette: rememberMeasurements ? readPalette() : [],
          updated_at: new Date().toISOString(),
        }, { onConflict: "user_id" });
      if (error) throw error;
      if (commitProfileName) {
        savedProfileFirstName = firstName;
        savedProfileLastName = lastName;
        profileName.textContent = firstName || signedInUser.email || "Mi Perfil";
        updateProfileGreeting(firstName, lastName);
      }
      return true;
    };
    const scheduleProfileSave = () => {
      window.clearTimeout(cloudSaveTimer);
      cloudSaveTimer = window.setTimeout(() => {
        saveProfile().catch(error => {
          showRememberStatus("No se pudieron sincronizar tus datos con Supabase.");
          console.error("No se pudo guardar el perfil en Supabase.", error);
        });
      }, 400);
    };
    const uploadProfilePhoto = async (user, file) => {
      const allowedTypes = new Set([
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/gif",
        "image/avif",
      ]);
      if (!allowedTypes.has(file.type)) {
        throw new Error("La foto debe estar en formato JPEG, PNG, WebP, GIF o AVIF.");
      }
      if (file.size > 10 * 1024 * 1024) {
        throw new Error("La foto supera el límite de 10 MB.");
      }
      const { error } = await supabaseClient.storage
        .from(profilePhotoBucket)
        .upload(profilePhotoPath(user), file, {
          cacheControl: "3600",
          contentType: file.type,
          upsert: true,
        });
      if (error) throw error;
      return profilePhotoPath(user);
    };
    const deleteProfilePhoto = async user => {
      const { error } = await supabaseClient.storage
        .from(profilePhotoBucket)
        .remove([profilePhotoPath(user)]);
      if (error) throw error;
    };
    const loadProfileAvatar = async (user, path) => {
      if (!path) {
        if (profileAvatarUrl) URL.revokeObjectURL(profileAvatarUrl);
        profileAvatarUrl = null;
        renderProfileAvatar(null);
        return;
      }
      if (path !== profileAvatarPath(user)) {
        throw new Error("La ruta de la foto de perfil no es válida.");
      }
      const { data, error } = await supabaseClient.storage
        .from(profilePhotoBucket)
        .createSignedUrl(path, 3600);
      if (error) throw error;
      if (profileAvatarUrl) URL.revokeObjectURL(profileAvatarUrl);
      profileAvatarUrl = data.signedUrl;
      renderProfileAvatar(profileAvatarUrl);
    };
    const uploadProfileAvatar = async (user, file) => {
      const path = profileAvatarPath(user);
      const { error } = await supabaseClient.storage
        .from(profilePhotoBucket)
        .upload(path, file, {
          cacheControl: "3600",
          contentType: file.type,
          upsert: true,
        });
      if (error) throw error;
      return path;
    };
    const queueProfilePhotoSync = operation => {
      const task = profilePhotoSyncQueue.then(operation);
      profilePhotoSyncQueue = task.then(() => undefined, () => undefined);
      return task;
    };
    const loadProfile = async user => {
      const { data, error } = await supabaseClient
        .from("user_profiles")
        .select("email, first_name, last_name, phone, bust, waist, hip, color_palette, remember_measurements, remember_photo, photo_path, avatar_path")
        .eq("user_id", user.id)
        .maybeSingle();
      if (error) {
        showAccountStatus(`No se pudo recuperar el perfil: ${error.message}`);
        console.error("No se pudo recuperar el perfil de Supabase.", error);
        throw error;
      }
      if (!data) {
        profileAvatarPathValue = null;
        await loadProfileAvatar(user, null);
        profileFirstNameInput.value = user.user_metadata?.first_name || "";
        profileLastNameInput.value = user.user_metadata?.last_name || "";
        savedProfileFirstName = profileFirstNameInput.value;
        savedProfileLastName = profileLastNameInput.value;
        profileName.textContent = profileFirstNameInput.value || user.email || "Mi Perfil";
        updateProfileGreeting(savedProfileFirstName, savedProfileLastName);
        profileEmailInput.value = user.email || "";
        showAccountStatus("Sesión iniciada. Completa tus datos de cuenta para guardarlos.");
        return false;
      }
      profileEmailInput.value = data.email || user.email || "";
      profileFirstNameInput.value = data.first_name || user.user_metadata?.first_name || "";
      profileLastNameInput.value = data.last_name || user.user_metadata?.last_name || "";
      savedProfileFirstName = profileFirstNameInput.value;
      savedProfileLastName = profileLastNameInput.value;
      profileName.textContent = profileFirstNameInput.value
        || data.email || user.email || "Mi Perfil";
      updateProfileGreeting(savedProfileFirstName, savedProfileLastName);
      profilePhoneInput.value = (data.phone || "")
        .replace(/^\+56 9 /, "").replace(" ", "");
      profileAvatarPathValue = data.avatar_path || null;
      await loadProfileAvatar(user, profileAvatarPathValue);
      const profileMeasures = {
        bust: data.bust,
        waist: data.waist,
        hip: data.hip,
      };
      syncCatalogMeasurementForm(profileMeasures);
      [[profileBustInput, "bust"], [profileWaistInput, "waist"], [profileHipInput, "hip"]]
        .forEach(([input, name]) => {
          if (input) input.value = typeof profileMeasures[name] === "number"
            ? String(profileMeasures[name])
            : "";
        });
      rememberCheckbox.checked = (
        data.remember_measurements === true || data.remember_photo === true
      );
      if (rememberCheckbox.checked && !isFreshTuCalceEntry) {
        measurementFields.forEach(field => {
          const value = typeof profileMeasures[field.name] === "number"
            ? profileMeasures[field.name]
            : data[field.name];
          if (typeof value === "number") {
            field.value = String(value);
            field.dispatchEvent(new Event("input", { bubbles: true }));
          }
        });
        try {
          saveMeasurements();
        } catch (storageError) {
          console.error("No se pudo conservar el perfil en este navegador.", storageError);
        }
      }
      if (Array.isArray(data.color_palette)) {
        window.dispatchEvent(new CustomEvent("matices:restore-palette", {
          detail: {
            palette: (
              rememberCheckbox.checked && !isFreshTuCalceEntry
                ? data.color_palette
                : []
            ),
          },
        }));
      }
      rememberPhotoInput.checked = data.remember_photo === true;
      rememberedPhotoPath = data.photo_path;
      if (
        rememberPhotoInput.checked
        && rememberedPhotoPath
        && !isFreshTuCalceEntry
      ) {
        if (rememberedPhotoPath !== profilePhotoPath(user)) {
          throw new Error("La ruta de la foto del perfil no es válida.");
        }
        const { data: photo, error: photoError } = await supabaseClient.storage
          .from(profilePhotoBucket)
          .download(rememberedPhotoPath);
        if (photoError) throw photoError;
        window.dispatchEvent(new CustomEvent("matices:restore-photo", {
          detail: {
            file: new File([photo], "foto-recordada", {
              type: photo.type || "image/jpeg",
              lastModified: Date.now(),
            }),
          },
        }));
      }
      showAccountStatus("Perfil recuperado de tu cuenta de Supabase.");
      return true;
    };
    const handleAuthSession = async session => {
      const user = session?.user ?? null;
      const userId = user?.id ?? null;
      if (userId === activeUserId) return;
      const previousUserId = activeUserId;
      if (checkoutAutoFilledAddressId || previousUserId) {
        fillCheckoutAddress(null);
        checkoutAddressEdited = false;
      }
      activeUserId = userId;
      profileLoadedUserId = null;
      signedInUser = user;
      savedAddresses = [];
      savedAddressesLoadedUserId = null;
      savedAddressesLoadError = false;
      setAuthControls(user);
      if (!user) {
        if (previousUserId) {
          pendingPhotoRemember = false;
          clearSelectedCatalogGarments();
          window.dispatchEvent(new Event("calce:clear-shopping-cart"));
          window.dispatchEvent(new CustomEvent("matices:clear-account-data"));
        }
        savedProfileFirstName = "";
        savedProfileLastName = "";
        rememberedPhotoPath = null;
        rememberCheckbox.checked = false;
        measurementFields.forEach(field => { field.value = ""; });
        localStorage.removeItem(rememberedEnabledKey);
        localStorage.removeItem(rememberedValuesKey);
        showAccountStatus("Inicia sesión para sincronizar de forma privada tus medidas y paleta.");
        finishAuthStateInitialization(false);
        redirectUnauthenticatedView();
        return;
      }
      showAccountStatus(`Sesión iniciada como ${user.email || "usuario"}. Recuperando perfil…`);
      const hasProfile = await loadProfile(user);
      profileLoadedUserId = user.id;
      try {
        await loadSavedAddresses(user);
      } catch (error) {
        if (signedInUser?.id !== user.id) return;
        savedAddresses = [];
        savedAddressesLoadedUserId = user.id;
        savedAddressesLoadError = true;
        renderProfileAddresses(user);
        renderCheckoutAddresses(user);
        if (profileAddressStatus) {
          profileAddressStatus.textContent =
            "No se pudieron cargar las direcciones. Revisa la configuración de Supabase.";
        }
        console.error("No se pudieron cargar las direcciones de envío.", error);
      }
      if (signedInUser?.id !== user.id) return;
      if (pendingPhotoRemember) {
        rememberCheckbox.checked = true;
        rememberPhotoInput.checked = true;
        if (latestSelectedPhoto) {
          rememberedPhotoPath = await uploadProfilePhoto(user, latestSelectedPhoto);
        }
        await saveProfile();
        pendingPhotoRemember = false;
      } else if (!hasProfile && (rememberCheckbox?.checked || rememberPhotoInput?.checked)) {
        if (rememberPhotoInput.checked && latestSelectedPhoto) {
          rememberedPhotoPath = await uploadProfilePhoto(user, latestSelectedPhoto);
        }
        await saveProfile();
      }
      finishAuthStateInitialization(true);
      if (new URLSearchParams(window.location.search).get("view") === "account") {
        window.location.assign(authReturnUrl);
      }
    };
    const credentials = () => {
      const email = emailInput.value.trim();
      const password = passwordInput.value;
      if (!emailInput.checkValidity() || !passwordInput.checkValidity() || !email || !password) {
        showAccountStatus("Ingresa un correo válido y una contraseña de al menos 8 caracteres.");
        return null;
      }
      const firstName = signUpNameInput?.value.trim() || "";
      const lastName = signUpLastNameInput?.value.trim() || "";
      if (authMode === "sign-up" && (!firstName || !lastName)) {
        showAccountStatus("Ingresa tu nombre y apellido para crear la cuenta.");
        (firstName ? signUpLastNameInput : signUpNameInput).focus();
        return null;
      }
      if (authMode === "sign-up" && password !== confirmPasswordInput.value) {
        showAccountStatus("Las contraseñas no coinciden.");
        confirmPasswordInput.focus();
        return null;
      }
      return { email, password, firstName, lastName };
    };
    authModeButtons.forEach(button => {
      button.addEventListener("click", () => {
        setAuthMode(button.dataset.authMode);
        showAccountStatus("");
      });
    });
    document.querySelectorAll("[data-open-account]").forEach(link => {
      link.addEventListener("click", event => {
        const currentQuery = new URLSearchParams(window.location.search);
        const currentView = currentQuery.get("view");
        if (currentView && currentView !== "account" && authReturnViews.includes(currentView)) {
          authReturnView = currentView;
          authReturnUrl = safeAuthReturnUrl(
            `${window.location.pathname}${window.location.search}${window.location.hash}`,
          ) || `/?view=${currentView}`;
        }
        const accountUrl = new URL(link.href, window.location.origin);
        accountUrl.searchParams.set("return_view", authReturnView);
        accountUrl.searchParams.set("return_to", authReturnUrl);
        link.href = `${accountUrl.pathname}${accountUrl.search}${accountUrl.hash}`;
        const homePanel = document.querySelector('[data-page-panel="home"]');
        if (homePanel?.hidden) return;
        event.preventDefault();
        setAuthMode(link.dataset.openAccount);
        showAccountStatus("");
        window.dispatchEvent(new CustomEvent("calce:open-account"));
        emailInput.focus({ preventScroll: true });
      });
    });
    [emailInput, passwordInput].forEach(input => {
      input.addEventListener("keydown", event => {
        if (event.key !== "Enter") return;
        event.preventDefault();
        (authMode === "sign-up" ? signUpButton : signInButton).click();
      });
    });

    signInButton.addEventListener("click", async () => {
      const values = credentials();
      if (!values || !supabaseClient) return;
      signInButton.disabled = true;
      try {
        const { error } = await supabaseClient.auth.signInWithPassword({
          email: values.email,
          password: values.password,
        });
        if (error) {
          showAccountStatus(`No se pudo iniciar sesión: ${error.message}`);
          console.error("No se pudo iniciar sesión en Supabase.", error);
        }
      } catch (error) {
        showAccountStatus(`No se pudo iniciar sesión: ${error.message}`);
        console.error("No se pudo iniciar sesión en Supabase.", error);
      } finally {
        signInButton.disabled = false;
      }
    });
    signUpButton.addEventListener("click", async () => {
      const values = credentials();
      if (!values || !supabaseClient) return;
      signUpButton.disabled = true;
      try {
        const emailRedirectUrl = new URL("/", window.location.origin);
        emailRedirectUrl.searchParams.set("view", "account");
        emailRedirectUrl.searchParams.set("auth_mode", "sign-in");
        emailRedirectUrl.searchParams.set("return_view", authReturnView);
        emailRedirectUrl.searchParams.set("return_to", authReturnUrl);
        const { data, error } = await supabaseClient.auth.signUp({
          email: values.email,
          password: values.password,
          options: {
            data: {
              first_name: values.firstName,
              last_name: values.lastName,
            },
            emailRedirectTo: emailRedirectUrl.toString(),
          },
        });
        if (error) {
          showAccountStatus(`No se pudo crear la cuenta: ${error.message}`);
          console.error("No se pudo crear la cuenta de Supabase.", error);
        } else if (!data.session) {
          showAccountStatus("Cuenta creada. Revisa tu correo para confirmar el registro.");
        } else {
          showAccountStatus("Cuenta creada. Recuperando tu perfil…");
        }
      } catch (error) {
        showAccountStatus(`No se pudo crear la cuenta: ${error.message}`);
        console.error("No se pudo crear la cuenta de Supabase.", error);
      } finally {
        signUpButton.disabled = false;
      }
    });
    signOutButton.addEventListener("click", async () => {
      if (!supabaseClient || !signedInUser) return;
      signOutButton.disabled = true;
      window.clearTimeout(cloudSaveTimer);
      try {
        const { error } = await supabaseClient.auth.signOut();
        if (error) {
          showAccountStatus(`No se pudo cerrar sesión: ${error.message}`);
          console.error("No se pudo cerrar la sesión de Supabase.", error);
        } else {
          await handleAuthSession(null);
          profileMenu.open = false;
          passwordInput.value = "";
          confirmPasswordInput.value = "";
          showAccountStatus("Sesión cerrada.");
        }
      } catch (error) {
        showAccountStatus(`No se pudo cerrar sesión: ${error.message}`);
        console.error("No se pudo cerrar la sesión de Supabase.", error);
      } finally {
        signOutButton.disabled = false;
      }
    });
    rememberCheckbox?.addEventListener("change", scheduleProfileSave);
    const formatProfilePhone = () => {
      if (!profilePhoneInput) return;
      const digits = profilePhoneInput.value.replace(/\D/g, "").slice(0, 8);
      profilePhoneInput.value = digits.length > 4
        ? `${digits.slice(0, 4)} ${digits.slice(4)}`
        : digits;
    };
    profilePhoneInput?.addEventListener("input", formatProfilePhone);
    saveProfileDataButton?.addEventListener("click", async () => {
      if (!signedInUser || !supabaseClient) return;
      const firstName = profileFirstNameInput.value.trim();
      const lastName = profileLastNameInput.value.trim();
      if (!firstName || !lastName) {
        profileDataStatus.textContent = "El nombre y el apellido son obligatorios.";
        return;
      }
      const phoneDigits = profilePhoneInput.value.replace(/\D/g, "");
      if (phoneDigits && phoneDigits.length !== 8) {
        profileDataStatus.textContent = "Ingresa los 8 dígitos de tu teléfono chileno.";
        profilePhoneInput.focus();
        return;
      }
      saveProfileDataButton.disabled = true;
      profileDataStatus.textContent = "Guardando datos de tu cuenta…";
      try {
        measurementFields.forEach(field => {
          const profileInput = {
            bust: profileBustInput,
            waist: profileWaistInput,
            hip: profileHipInput,
          }[field.name];
          field.value = profileInput?.value || "";
        });
        rememberCheckbox.checked = true;
        const saved = await saveProfile(true, true);
        if (saved) {
          profileDataStatus.textContent = "Datos guardados. Las medidas se sincronizaron con Tu Calce.";
          measurementFields.forEach(field => {
            field.dispatchEvent(new Event("input", { bubbles: true }));
          });
        }
      } catch (error) {
        profileDataStatus.textContent = `No se pudieron guardar los datos: ${error.message}`;
        console.error("No se pudieron guardar los datos de cuenta.", error);
      } finally {
        saveProfileDataButton.disabled = false;
      }
    });
    profileAvatarInput?.addEventListener("change", async () => {
      const file = profileAvatarInput.files?.[0];
      if (!file || !signedInUser || !supabaseClient) return;
      const allowedTypes = new Set([
        "image/jpeg", "image/png", "image/webp", "image/gif", "image/avif",
      ]);
      if (!allowedTypes.has(file.type) || file.size > 10 * 1024 * 1024) {
        profileDataStatus.textContent = "Elige una imagen compatible de hasta 10 MB.";
        profileAvatarInput.value = "";
        return;
      }
      try {
        profileAvatarPathValue = await uploadProfileAvatar(signedInUser, file);
        await saveProfile();
        await loadProfileAvatar(signedInUser, profileAvatarPathValue);
        profileDataStatus.textContent = "Foto de perfil actualizada.";
      } catch (error) {
        profileDataStatus.textContent = `No se pudo actualizar la foto: ${error.message}`;
        console.error("No se pudo guardar la foto de perfil.", error);
      }
    });
    removeProfileAvatarButton?.addEventListener("click", async () => {
      const user = signedInUser;
      const path = profileAvatarPathValue;
      if (!user || !supabaseClient || !path) return;
      if (path !== profileAvatarPath(user)) {
        profileDataStatus.textContent = "No se pudo quitar la foto de perfil.";
        console.error("La ruta de la foto de perfil no es válida.");
        return;
      }
      if (!window.confirm("¿Quieres quitar tu foto de perfil?")) return;

      removeProfileAvatarButton.disabled = true;
      profileDataStatus.textContent = "Quitando foto de perfil…";
      try {
        const { error } = await supabaseClient
          .from("user_profiles")
          .update({ avatar_path: null })
          .eq("user_id", user.id);
        if (error) throw error;
      } catch (error) {
        profileDataStatus.textContent = `No se pudo quitar la foto: ${error.message}`;
        console.error("No se pudo quitar la foto del perfil.", error);
        removeProfileAvatarButton.disabled = false;
        return;
      }

      profileAvatarPathValue = null;
      await loadProfileAvatar(user, null);
      try {
        const { error } = await supabaseClient.storage
          .from(profilePhotoBucket)
          .remove([path]);
        if (error) throw error;
        profileDataStatus.textContent = "Foto de perfil eliminada.";
      } catch (error) {
        profileDataStatus.textContent = (
          "La foto se quitó del perfil, pero no se pudo eliminar su archivo "
          + `del almacenamiento: ${error.message}`
        );
        console.error("No se pudo eliminar la foto del perfil en Supabase Storage.", error);
      } finally {
        removeProfileAvatarButton.disabled = false;
      }
    });
    window.addEventListener("matices:photo-selected", event => {
      latestSelectedPhoto = event.detail?.file;
      if (rememberPhotoInput.checked && !signedInUser) {
        pendingPhotoRemember = true;
      }
      if (
        !latestSelectedPhoto
        || !supabaseClient
        || !signedInUser
        || profileLoadedUserId !== signedInUser.id
        || !rememberPhotoInput.checked
      ) return;
      queueProfilePhotoSync(async () => {
        const user = signedInUser;
        if (!user || profileLoadedUserId !== user.id || !rememberPhotoInput.checked) return false;
        rememberedPhotoPath = await uploadProfilePhoto(user, latestSelectedPhoto);
        await saveProfile();
        return true;
      })
        .then(saved => {
          if (saved) showPhotoRememberStatus("Foto guardada de forma privada en tu cuenta.");
        })
        .catch(error => {
          showPhotoRememberStatus(`No se pudo guardar la foto en tu cuenta: ${error.message}`);
          console.error("No se pudo guardar la foto del perfil en Supabase.", error);
        });
    });
    window.addEventListener("matices:photo-remember-changed", async event => {
      const { enabled, file } = event.detail || {};
      if (enabled) {
        rememberCheckbox.checked = true;
        try {
          saveMeasurements();
        } catch (error) {
          console.error("No se pudieron recordar las medidas en este navegador.", error);
        }
        if (file) latestSelectedPhoto = file;
      }
      if (!signedInUser || profileLoadedUserId !== signedInUser.id) {
        pendingPhotoRemember = enabled === true;
        return;
      }
      if (
        !supabaseClient
        || !signedInUser
      ) return;
      window.clearTimeout(cloudSaveTimer);
      try {
        await queueProfilePhotoSync(async () => {
          const user = signedInUser;
          if (!user || profileLoadedUserId !== user.id) return;
          if (enabled && file) {
            latestSelectedPhoto = file;
            rememberedPhotoPath = await uploadProfilePhoto(user, file);
          } else if (!enabled) {
            await deleteProfilePhoto(user);
            rememberedPhotoPath = null;
          }
          await saveProfile();
        });
        showPhotoRememberStatus(enabled
          ? "La preferencia de foto se sincronizó con tu cuenta."
          : "La foto se eliminó de tu cuenta.");
      } catch (error) {
        showPhotoRememberStatus(`No se pudo sincronizar la foto con tu cuenta: ${error.message}`);
        console.error("No se pudo sincronizar la preferencia de foto.", error);
      }
    });
    window.addEventListener("matices:photo-removed", async () => {
      latestSelectedPhoto = null;
      if (
        !supabaseClient
        || !signedInUser
        || profileLoadedUserId !== signedInUser.id
      ) return;
      window.clearTimeout(cloudSaveTimer);
      try {
        await queueProfilePhotoSync(async () => {
          const user = signedInUser;
          if (!user || profileLoadedUserId !== user.id) return;
          await deleteProfilePhoto(user);
          rememberedPhotoPath = null;
          await saveProfile();
        });
        showPhotoRememberStatus("La foto se eliminó del navegador y de tu cuenta.");
      } catch (error) {
        showPhotoRememberStatus(`No se pudo eliminar la foto de tu cuenta: ${error.message}`);
        console.error("No se pudo eliminar la foto del perfil en Supabase.", error);
      }
    });
    measurementFields.forEach(field => field.addEventListener("input", scheduleProfileSave));
    window.addEventListener("matices:palette-updated", scheduleProfileSave);

    if (!supabaseUrl || !supabaseKey) {
      signInButton.disabled = true;
      signUpButton.disabled = true;
      signOutButton.hidden = true;
      showAccountStatus("Falta configurar SUPABASE_PUBLISHABLE_KEY en el entorno del servidor.");
      finishAuthStateInitialization(false);
      redirectUnauthenticatedView();
    } else {
      signInButton.disabled = true;
      signUpButton.disabled = true;
      showAccountStatus("Conectando con el servicio de cuentas…");
      import("https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2/+esm")
        .then(({ createClient }) => {
          supabaseClient = createClient(supabaseUrl, supabaseKey, {
            auth: { storage: authStorage },
          });
          window.calceSupabaseClient = supabaseClient;
          window.dispatchEvent(new CustomEvent("calce:supabase-ready", {
            detail: { client: supabaseClient },
          }));
          supabaseClient.auth.onAuthStateChange((_event, session) => {
            window.setTimeout(() => {
              handleAuthSession(session).catch(error => {
                showAccountStatus(`No se pudo cargar el perfil: ${error.message}`);
                finishAuthStateInitialization(Boolean(session?.user));
                console.error("No se pudo procesar la sesión de Supabase.", error);
              });
            }, 0);
          });
          return supabaseClient.auth.getSession();
        })
        .then(({ data, error }) => {
          if (error) throw error;
          signInButton.disabled = false;
          signUpButton.disabled = false;
          return handleAuthSession(data.session);
        })
        .catch(error => {
          signInButton.disabled = true;
          signUpButton.disabled = true;
          showAccountStatus(`No se pudo conectar con Supabase: ${error.message}`);
          finishAuthStateInitialization(false);
          redirectUnauthenticatedView();
          console.error("No se pudo inicializar Supabase.", error);
        });
    }
    setAuthMode(authMode);
  }
});
syncCatalogLinkMeasurements();

document.querySelectorAll("[data-carousel]").forEach(carousel => {
  const cards = Array.from(carousel.querySelectorAll("[data-carousel-card]"));
  const previousButton = carousel.querySelector("[data-previous]");
  const nextButton = carousel.querySelector("[data-next]");
  const recommendedButton = carousel.querySelector("[data-recommended]");
  const position = carousel.querySelector("[data-carousel-position]");
  let currentIndex = 0;

  if (!cards.length || !previousButton || !nextButton || !position || !recommendedButton) {
    return;
  }

  const showCard = index => {
    currentIndex = Math.max(0, Math.min(index, cards.length - 1));
    cards.forEach((card, cardIndex) => {
      const isVisible = cardIndex === currentIndex;
      card.hidden = !isVisible;
      card.setAttribute("aria-hidden", String(!isVisible));
    });
    previousButton.disabled = currentIndex === 0;
    nextButton.disabled = currentIndex === cards.length - 1;
    recommendedButton.classList.toggle("active", currentIndex === 0);
    recommendedButton.setAttribute("aria-pressed", String(currentIndex === 0));
    position.textContent = currentIndex === 0
      ? `Recomendado · 1 de ${cards.length}`
      : `Opción ${currentIndex + 1} de ${cards.length}`;
  };

  previousButton.addEventListener("click", () => showCard(currentIndex - 1));
  nextButton.addEventListener("click", () => showCard(currentIndex + 1));
  recommendedButton.addEventListener("click", () => showCard(0));
  showCard(0);
});

document.querySelectorAll("[data-garment-catalog]").forEach(catalog => {
  const sortSelect = catalog.querySelector("[data-catalog-sort]");
  const itemsContainer = catalog.querySelector("[data-catalog-items]");
  const searchForm = catalog.querySelector("[data-catalog-search-form]");
  const searchInput = searchForm?.querySelector("[data-catalog-search]");
  const storeFilter = catalog.querySelector("[data-catalog-store-filter]");
  const typeFilter = catalog.querySelector("[data-catalog-type-filter]");
  const sizeFilter = catalog.querySelector("[data-catalog-size-filter]");
  const brandFilter = catalog.querySelector("[data-catalog-brand-filter]");
  const minPriceFilter = catalog.querySelector("[data-catalog-min-price]");
  const maxPriceFilter = catalog.querySelector("[data-catalog-max-price]");
  const resultCount = catalog.querySelector("[data-catalog-result-count]");
  const heading = catalog.querySelector("[data-catalog-heading]");
  const filtersDialog = catalog.querySelector("[data-catalog-filters-dialog]");
  const openFiltersButton = catalog.querySelector("[data-catalog-open-filters]");
  const closeFiltersButton = catalog.querySelector("[data-catalog-close-filters]");
  const clearFiltersButton = catalog.querySelector("[data-catalog-clear-filters]");
  const applyFiltersButton = catalog.querySelector("[data-catalog-apply-filters]");
  const filterCount = catalog.querySelector("[data-catalog-filter-count]");
  const viewCount = catalog.querySelector(".catalog-view-count");
  const viewButtons = catalog.querySelectorAll("[data-catalog-view]");
  const selectionBar = catalog.querySelector("[data-catalog-selection-bar]");
  const selectionStatus = catalog.querySelector("[data-catalog-selection-status]");
  const tryOnButton = catalog.querySelector("[data-catalog-try-on]");
  const parisSizeDialog = catalog.querySelector("[data-catalog-paris-size-dialog]");
  const parisSizeStatus = catalog.querySelector("[data-catalog-paris-size-status]");
  const parisSizeSelectField = catalog.querySelector(
    "[data-catalog-paris-size-select-field]",
  );
  const parisSizeSelect = catalog.querySelector("[data-catalog-paris-size-select]");
  const parisSizeTextField = catalog.querySelector(
    "[data-catalog-paris-size-text-field]",
  );
  const parisSizeTextInput = catalog.querySelector("[data-catalog-paris-size-text]");
  const parisSizeConfirmButton = catalog.querySelector(
    "[data-catalog-paris-size-confirm]",
  );
  const parisSizeCloseButton = catalog.querySelector("[data-catalog-paris-size-close]");
  const parisSizeCancelButton = catalog.querySelector(
    "[data-catalog-paris-size-cancel]",
  );
  const pagination = catalog.querySelector("[data-catalog-pagination]");
  const previousPageButton = catalog.querySelector("[data-catalog-previous]");
  const nextPageButton = catalog.querySelector("[data-catalog-next]");
  const pageLabel = catalog.querySelector("[data-catalog-page]");
  const catalogPagePanel = catalog.closest('[data-page-panel="catalog"]');
  const catalogViewActive = Boolean(catalogPagePanel && !catalogPagePanel.hidden);
  if (searchForm && catalogViewActive) {
    searchForm.classList.add("catalog-search-form--catalog");
  }

  if (
    !sortSelect || !itemsContainer || !searchInput || !storeFilter ||
    !searchForm || !typeFilter || !sizeFilter || !brandFilter ||
    !minPriceFilter || !maxPriceFilter || !resultCount ||
    !selectionStatus || !tryOnButton ||
    !pagination || !previousPageButton || !nextPageButton || !pageLabel
  ) {
    return;
  }

  let currentPage = Number(catalog.dataset.catalogPageIndex) || 0;
  const selectedCatalogGarments = new Map(
    readSelectedCatalogGarments().map(product => [product.product_url, product]),
  );
  let requestNumber = 0;
  let activeController;
  let searchTimer;
  let pendingCatalogSizeSelection = null;

  const updateSelection = () => {
    const count = selectedCatalogGarments.size;
    if (selectionBar) selectionBar.hidden = count === 0;
    catalog.classList.toggle("has-selection", count > 0);
    selectionStatus.textContent = count
      ? `${count} ${count === 1 ? "prenda seleccionada" : "prendas seleccionadas"} para el Probador`
      : "Ninguna prenda seleccionada";
    tryOnButton.disabled = count === 0;
    tryOnButton.textContent = count ? "Probar" : "Selecciona prendas para probarte";
  };

  const updateFilterSummary = () => {
    const activeFilters = [
      storeFilter,
      typeFilter,
      sizeFilter,
      brandFilter,
      minPriceFilter,
      maxPriceFilter,
    ].filter(filter => filter.value.trim()).length;
    if (filterCount) filterCount.textContent = String(activeFilters);
  };

  const validateCatalogPriceRange = () => {
    const minimum = minPriceFilter.value.trim();
    const maximum = maxPriceFilter.value.trim();
    const inverted = minimum && maximum && Number(minimum) > Number(maximum);
    const message = inverted
      ? "El precio mínimo no puede ser mayor que el precio máximo."
      : "";
    minPriceFilter.setCustomValidity(message);
    maxPriceFilter.setCustomValidity(message);
    minPriceFilter.setAttribute("aria-invalid", String(Boolean(message)));
    maxPriceFilter.setAttribute("aria-invalid", String(Boolean(message)));
    if (applyFiltersButton) applyFiltersButton.disabled = Boolean(message);
    if (message) resultCount.textContent = message;
    return !message;
  };

  const updateHeading = () => {
    if (!heading) return;
    const searchTerm = searchInput.value.trim();
    heading.classList.toggle(
      "catalog-heading-title--search",
      Boolean(searchTerm),
    );
    heading.textContent = searchTerm
      ? `Tus resultados de búsqueda para ${searchTerm}`
      : "Catálogo";
  };

  const updateResultTotal = total => {
    if (applyFiltersButton) {
      applyFiltersButton.dataset.catalogTotal = String(total);
      applyFiltersButton.textContent = `Mostrar ${total} productos`;
    }
    if (viewCount) viewCount.textContent = `${total} prendas`;
  };

  const setCatalogView = view => {
    itemsContainer.dataset.view = view;
    viewButtons.forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.catalogView === view));
    });
  };

  const persistCatalogSelection = (productUrl, previousProduct) => {
    try {
      sessionStorage.setItem(
        catalogSelectionStorageKey,
        JSON.stringify(Array.from(selectedCatalogGarments.values())),
      );
      window.dispatchEvent(new Event("calce:catalog-selection-updated"));
      return true;
    } catch (error) {
      if (previousProduct) {
        selectedCatalogGarments.set(productUrl, previousProduct);
      } else {
        selectedCatalogGarments.delete(productUrl);
      }
      resultCount.textContent = "No se pudo guardar la selección para el Probador.";
      console.error("No se pudo guardar la selección del catálogo.", error);
      return false;
    }
  };

  const selectedCatalogSize = () => {
    if (!parisSizeSelectField?.hidden) {
      const selectedOption = parisSizeSelect?.selectedOptions[0];
      return selectedOption && !selectedOption.disabled
        ? selectedOption.value.trim()
        : "";
    }
    if (!parisSizeTextField?.hidden) return parisSizeTextInput?.value.trim() || "";
    return "";
  };
  const updateCatalogSizeConfirmButton = () => {
    if (parisSizeConfirmButton) {
      parisSizeConfirmButton.disabled = !selectedCatalogSize();
    }
  };
  const openCatalogSizeDialog = (checkbox, sizeInput, confirmSelection) => {
    if (!parisSizeDialog || !parisSizeSelect || !parisSizeTextInput || !sizeInput) {
      resultCount.textContent = "No se pudo abrir la selección de talla.";
      return false;
    }
    const availableOptions = sizeInput.tagName === "SELECT"
      ? Array.from(sizeInput.options).filter(option => option.value.trim())
      : [];
    const hasAvailableSizes = availableOptions.length > 0;
    const hasInStockSizes = availableOptions.some(option => !option.disabled);
    if (parisSizeSelectField) parisSizeSelectField.hidden = !hasAvailableSizes;
    if (parisSizeTextField) parisSizeTextField.hidden = hasAvailableSizes;
    parisSizeSelect.replaceChildren(
      ...(hasAvailableSizes
        ? Array.from(sizeInput.options, option => option.cloneNode(true))
        : []),
    );
    parisSizeSelect.value = hasAvailableSizes
      ? availableOptions.find(
        option => option.value === sizeInput.value && !option.disabled,
      )?.value || ""
      : "";
    parisSizeTextInput.value = hasAvailableSizes ? "" : sizeInput.value;
    if (parisSizeStatus) {
      parisSizeStatus.textContent = !hasAvailableSizes
        ? "No hay tallas predefinidas; escribe la talla que quieres probarte."
        : hasInStockSizes
          ? ""
          : "No hay tallas con stock disponibles.";
    }
    pendingCatalogSizeSelection = { checkbox, confirmSelection };
    updateCatalogSizeConfirmButton();
    parisSizeDialog.showModal();
    (hasAvailableSizes ? parisSizeSelect : parisSizeTextInput).focus();
    return true;
  };
  parisSizeSelect?.addEventListener("change", () => {
    if (parisSizeStatus) parisSizeStatus.textContent = "";
    updateCatalogSizeConfirmButton();
  });
  parisSizeTextInput?.addEventListener("input", updateCatalogSizeConfirmButton);
  parisSizeConfirmButton?.addEventListener("click", () => {
    const selectedSize = selectedCatalogSize();
    if (!pendingCatalogSizeSelection) return;
    if (!selectedSize) {
      if (parisSizeStatus) parisSizeStatus.textContent = "Selecciona o escribe una talla.";
      return;
    }
    const pendingSelection = pendingCatalogSizeSelection;
    pendingCatalogSizeSelection = null;
    pendingSelection.confirmSelection(selectedSize);
    parisSizeDialog?.close();
  });
  parisSizeCloseButton?.addEventListener("click", () => parisSizeDialog?.close());
  parisSizeCancelButton?.addEventListener("click", () => parisSizeDialog?.close());
  parisSizeDialog?.addEventListener("close", () => {
    if (pendingCatalogSizeSelection) {
      pendingCatalogSizeSelection.checkbox.checked = false;
      pendingCatalogSizeSelection = null;
    }
    if (parisSizeSelectField) parisSizeSelectField.hidden = true;
    if (parisSizeTextField) parisSizeTextField.hidden = true;
    if (parisSizeSelect) parisSizeSelect.replaceChildren();
    if (parisSizeTextInput) parisSizeTextInput.value = "";
    if (parisSizeStatus) parisSizeStatus.textContent = "";
    if (parisSizeConfirmButton) parisSizeConfirmButton.disabled = true;
  });
  parisSizeDialog?.addEventListener("click", event => {
    if (event.target === parisSizeDialog) parisSizeDialog.close();
  });

  const bindCard = item => {
    const checkbox = item.querySelector("[data-catalog-select]");
    if (checkbox) {
      const productUrl = item.querySelector(".catalog-buy-link")?.href;
      const productName = item.querySelector(".catalog-item-info h3")?.textContent?.trim();
      const quantityInput = item.querySelector("[data-catalog-quantity]");
      const sizeInput = item.querySelector("[data-catalog-size-choice]");
      if (item.dataset.catalogStore === "Paris") updateParisSizeSelect(sizeInput);
      const persistSelectedProduct = (selectedUrl, previousProduct, selectedSize) => {
        const quantity = quantityInput ? Number(quantityInput.value) : 1;
        selectedCatalogGarments.set(selectedUrl, {
          product_url: selectedUrl,
          image_url: item.querySelector(".catalog-image")?.src || "",
          store: item.dataset.catalogStore || "",
          brand: item.dataset.catalogBrand || "",
          title: productName,
          size: item.dataset.catalogSize || "",
          selected_size: selectedSize,
          quantity: Number.isSafeInteger(quantity) && quantity > 0
            ? quantity
            : 1,
          price_clp: Number(item.dataset.catalogPrice) || null,
          category: item.dataset.catalogTryOnCategory || "",
        });
        if (!persistCatalogSelection(selectedUrl, previousProduct)) {
          checkbox.checked = Boolean(previousProduct);
          updateSelection();
          return false;
        }
        checkbox.checked = true;
        checkbox.setAttribute("aria-label", `Quitar ${productName} del Probador`);
        updateSelection();
        return true;
      };
      const savedProduct = productUrl
        ? selectedCatalogGarments.get(productUrl)
        : null;
      checkbox.checked = Boolean(savedProduct);
      if (savedProduct) {
        if (quantityInput) {
          quantityInput.value = String(savedProduct.quantity || 1);
        }
        if (sizeInput) sizeInput.value = savedProduct.selected_size || "";
      }
      if (productName) {
        checkbox.setAttribute(
          "aria-label",
          checkbox.checked
            ? `Quitar ${productName} del Probador`
            : `Seleccionar ${productName} para el Probador`,
        );
      }
      checkbox.addEventListener("change", () => {
        const productLink = item.querySelector(".catalog-buy-link");
        if (!productLink || !productName) {
          checkbox.checked = false;
          resultCount.textContent = "No se pudo identificar la prenda seleccionada.";
          return;
        }

        const selectedUrl = productLink.href;
        const previousProduct = selectedCatalogGarments.get(selectedUrl);
        if (checkbox.checked) {
          if (item.dataset.catalogStore !== "Vestua") {
            checkbox.checked = false;
            openCatalogSizeDialog(
              checkbox,
              sizeInput,
              selectedSize => {
                if (sizeInput) sizeInput.value = selectedSize;
                persistSelectedProduct(selectedUrl, previousProduct, selectedSize);
              },
            );
            return;
          }
          persistSelectedProduct(selectedUrl, previousProduct, sizeInput?.value.trim() || "");
          return;
        }
        selectedCatalogGarments.delete(selectedUrl);
        if (!persistCatalogSelection(selectedUrl, previousProduct)) {
          checkbox.checked = Boolean(previousProduct);
          updateSelection();
          return;
        }
        checkbox.setAttribute(
          "aria-label",
          checkbox.checked
            ? `Quitar ${productName} del Probador`
            : `Seleccionar ${productName} para el Probador`,
        );
        updateSelection();
      });

      const persistPurchaseDetails = () => {
        if (!checkbox.checked || !productUrl) return;
        const previousProduct = selectedCatalogGarments.get(productUrl);
        if (!previousProduct) return;
        const quantity = quantityInput ? Number(quantityInput.value) : 1;
        if (!Number.isSafeInteger(quantity) || quantity < 1) {
          resultCount.textContent = "Indica una cantidad válida (mínimo 1).";
          if (quantityInput) quantityInput.value = String(previousProduct.quantity || 1);
          return;
        }
        selectedCatalogGarments.set(productUrl, {
          ...previousProduct,
          quantity,
          selected_size: sizeInput?.value.trim() || "",
        });
        if (!persistCatalogSelection(productUrl, previousProduct)) {
          if (quantityInput) {
            quantityInput.value = String(previousProduct.quantity || 1);
          }
          if (sizeInput) sizeInput.value = previousProduct.selected_size || "";
        }
      };
      quantityInput?.addEventListener("change", persistPurchaseDetails);
      sizeInput?.addEventListener("change", persistPurchaseDetails);
    }

    const image = item.querySelector(".catalog-image");
    if (!image) return;
    image.addEventListener(
      "error",
      () => {
        item.remove();
      },
      { once: true },
    );
    if (image.complete && image.naturalWidth === 0) image.dispatchEvent(new Event("error"));
  };
  catalog.querySelectorAll("[data-catalog-card]").forEach(bindCard);
  document.querySelectorAll(
    '[data-try-on-recommendations-outfits] [data-catalog-card]',
  ).forEach(bindCard);
  updateSelection();

  const loadPage = async page => {
    const requestId = ++requestNumber;
    activeController?.abort();
    activeController = new AbortController();
    const params = new URLSearchParams(window.location.search);
    params.set("search", searchInput.value.trim());
    params.set("store", storeFilter.value);
    params.set("type", typeFilter.value);
    params.set("size", sizeFilter.value);
    params.set("brand", brandFilter.value);
    params.set("min_price", minPriceFilter.value);
    params.set("max_price", maxPriceFilter.value);
    params.set("sort", sortSelect.value);
    params.set("page", String(page));

    try {
      const response = await fetch(`/api/catalog?${params}`, {
        signal: activeController.signal,
      });
      if (!response.ok) {
        throw new Error(`El servidor respondió HTTP ${response.status}.`);
      }
      const data = await readJsonResponse(response, "Catálogo");
      if (requestId !== requestNumber) return;
      for (const key of [
        "search", "store", "type", "size", "brand", "min_price", "max_price",
      ]) {
        if (!params.get(key)?.trim()) params.delete(key);
      }
      window.history.replaceState(
        window.history.state,
        "",
        `${window.location.pathname}?${params.toString()}${window.location.hash}`,
      );
      const template = document.createElement("template");
      template.innerHTML = data.cards;
      itemsContainer.replaceChildren(template.content);
      currentPage = data.page;
      catalog.dataset.catalogPageIndex = String(currentPage);
      resultCount.textContent = data.result_text;
      updateResultTotal(data.total);
      updateFilterSummary();
      updateHeading();
      pageLabel.textContent = data.page_text;
      previousPageButton.disabled = currentPage === 0;
      nextPageButton.disabled = currentPage >= data.pages - 1;
      pagination.hidden = data.pages <= 1;
      itemsContainer.querySelectorAll("[data-catalog-card]").forEach(bindCard);
      window.dispatchEvent(new Event("calce:catalog-cards-rendered"));
      updateSelection();
    } catch (error) {
      if (error.name === "AbortError") return;
      resultCount.textContent = "No se pudo cargar el catálogo. Inténtalo nuevamente.";
      console.error("No se pudo cargar la página del catálogo.", error);
    }
  };

  window.addEventListener("calce:catalog-profile-measurements-loaded", () => {
    if (!catalogViewActive) return;
    const measurementForm = catalog.querySelector(
      "[data-catalog-measurement-form]",
    );
    if (!measurementForm) return;
    const params = new URLSearchParams(window.location.search);
    ["bust", "waist", "hip"].forEach(name => {
      const value = measurementForm.querySelector(`[name="${name}"]`)?.value.trim();
      if (value) params.set(name, value);
    });
    window.history.replaceState(
      window.history.state,
      "",
      `${window.location.pathname}?${params.toString()}${window.location.hash}`,
    );
    loadPage(0);
  });

  sortSelect.addEventListener("change", () => loadPage(0));
  [
    storeFilter,
    typeFilter,
    sizeFilter,
    brandFilter,
    minPriceFilter,
    maxPriceFilter,
  ].forEach(filter => {
    filter.addEventListener("change", () => {
      updateFilterSummary();
      if (!validateCatalogPriceRange()) return;
      loadPage(0);
    });
  });
  [minPriceFilter, maxPriceFilter].forEach(filter => {
    filter.addEventListener("input", validateCatalogPriceRange);
  });
  openFiltersButton?.addEventListener("click", () => {
    filtersDialog?.showModal();
    openFiltersButton.setAttribute("aria-expanded", "true");
  });
  closeFiltersButton?.addEventListener("click", () => filtersDialog?.close());
  applyFiltersButton?.addEventListener("click", () => filtersDialog?.close());
  clearFiltersButton?.addEventListener("click", () => {
    [
      storeFilter,
      typeFilter,
      sizeFilter,
      brandFilter,
      minPriceFilter,
      maxPriceFilter,
    ].forEach(filter => {
      filter.value = "";
    });
    const measurementForm = catalog.querySelector(
      "[data-catalog-measurement-form]",
    );
    ["bust", "waist", "hip"].forEach(name => {
      const field = measurementForm?.querySelector(`[name="${name}"]`);
      if (field) field.value = "";
    });
    const params = new URLSearchParams(window.location.search);
    ["bust", "waist", "hip"].forEach(name => params.delete(name));
    window.history.replaceState(
      window.history.state,
      "",
      `${window.location.pathname}?${params.toString()}${window.location.hash}`,
    );
    validateCatalogPriceRange();
    updateFilterSummary();
    loadPage(0);
  });
  filtersDialog?.addEventListener("close", () => {
    openFiltersButton?.setAttribute("aria-expanded", "false");
  });
  filtersDialog?.addEventListener("click", event => {
    if (event.target === filtersDialog) filtersDialog.close();
  });
  viewButtons.forEach(button => {
    button.addEventListener("click", () => setCatalogView(button.dataset.catalogView));
  });
  updateFilterSummary();
  validateCatalogPriceRange();
  if (applyFiltersButton) {
    updateResultTotal(Number(applyFiltersButton.dataset.catalogTotal) || 0);
  }
  viewButtons.forEach(button => {
    if (button.getAttribute("aria-pressed") === "true") {
      setCatalogView(button.dataset.catalogView);
    }
  });
  searchForm.addEventListener("submit", event => {
    if (!catalogViewActive) return;
    event.preventDefault();
    window.clearTimeout(searchTimer);
    loadPage(0);
  });
  previousPageButton.addEventListener("click", () => {
    loadPage(currentPage - 1);
    catalog.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  nextPageButton.addEventListener("click", () => {
    loadPage(currentPage + 1);
    catalog.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  tryOnButton.addEventListener("click", async () => {
    if (!selectedCatalogGarments.size) return;
    tryOnButton.disabled = true;
    const photoSaved = await tryOnPhotoSavePromise;
    if (!photoSaved) {
      resultCount.textContent =
        "No se pudo preparar la foto para el Probador. Elige otra en la pestaña Probador.";
      updateSelection();
      return;
    }
    window.location.assign(
      document.getElementById("try-on-link")?.href || "/?view=try-on",
    );
  });
  window.addEventListener("calce:catalog-selection-cleared", () => {
    selectedCatalogGarments.clear();
    itemsContainer.querySelectorAll("[data-catalog-select]").forEach(checkbox => {
      checkbox.checked = false;
      const productName = checkbox
        .closest("[data-catalog-card]")
        ?.querySelector(".catalog-item-info h3")
        ?.textContent
        ?.trim();
      if (productName) {
        checkbox.setAttribute(
          "aria-label",
          `Seleccionar ${productName} para el Probador`,
        );
      }
    });
    updateSelection();
  });
  if (catalogViewActive) {
    searchInput.addEventListener("input", () => {
      updateHeading();
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(() => loadPage(0), 250);
    });
  }
});

(() => {
  const wizard = document.getElementById("style-wizard");
  if (!wizard) return;

  const profileMenu = document.querySelector("[data-profile-menu]");
  const profileSavedProfilesButton = document.querySelector(
    "[data-open-saved-calce-profiles]",
  );
  const savedCalceProfilesDialog = document.querySelector(
    "[data-saved-calce-profiles-dialog]",
  );
  const savedCalceProfilesCloseButton = document.querySelector(
    "[data-saved-calce-profiles-close]",
  );
  const savedCalceProfilesStatus = document.querySelector(
    "[data-saved-calce-profiles-status]",
  );
  const savedCalceProfilesList = document.querySelector(
    "[data-saved-calce-profiles-list]",
  );
  const fileInput = document.getElementById("matices-photo-input");
  const preview = document.getElementById("matices-preview");
  const previewBox = document.getElementById("matices-preview-box");
  const photoDropZone = wizard.querySelector("[data-photo-drop-zone]");
  const photoActions = wizard.querySelector("[data-photo-actions]");
  const removePhotoButton = wizard.querySelector("[data-photo-remove]");
  const status = document.getElementById("matices-status");
  const nextButton = document.getElementById("matices-next-step");
  const cameraButton = wizard.querySelector("[data-camera-open]");
  const cameraPanel = wizard.querySelector("[data-camera-panel]");
  const cameraVideo = document.getElementById("matices-camera-video");
  const captureButton = wizard.querySelector("[data-camera-capture]");
  const cancelCameraButton = wizard.querySelector("[data-camera-cancel]");
  const rememberBox = document.getElementById("matices-remember");
  const rememberRow = document.getElementById("matices-remember-row");
  const rememberStatus = document.getElementById("matices-remember-status");
  const savedCalcePhotosSelect = wizard.querySelector(
    "[data-calce-saved-photos-select]",
  );
  const savedCalcePhotoTooltip = wizard.querySelector(
    "[data-calce-saved-photo-tooltip]",
  );
  const savedCalcePhotosStatus = wizard.querySelector(
    "[data-calce-saved-photos-status]",
  );
  const calceSaveDialog = wizard.querySelector("[data-calce-save-dialog]");
  const openCalceSaveDialogButton = wizard.querySelector(
    "[data-calce-open-save-dialog]",
  );
  const calceSaveForm = wizard.querySelector("[data-calce-save-form]");
  const saveCalcePhotoButton = wizard.querySelector(
    "[data-calce-save-photo-button]",
  );
  const calcePhotoNameInput = wizard.querySelector("[data-calce-photo-name]");
  const calcePhotoSaveStatus = wizard.querySelector(
    "[data-calce-photo-save-status]",
  );
  const paletteSummaryStatus = wizard.querySelector("[data-palette-summary-status]");
  const paletteSummaryColors = wizard.querySelector("[data-palette-summary-colors]");
  const sizeSummaryStatus = wizard.querySelector("[data-size-summary-status]");
  const sizeSummarySizes = wizard.querySelector("[data-size-summary-sizes]");
  const sizeSummaryMeasures = wizard.querySelector("[data-size-summary-measures]");
  const progressFill = document.querySelector("[data-wizard-progress-fill]");
  const progressBar = document.querySelector(".wizard-progress-bar");
  const wizardSteps = Array.from(document.querySelectorAll(".wizard-progress-steps span"));
  const panels = Array.from(wizard.querySelectorAll("[data-wizard-panel]"));
  const accountPanel = wizard.querySelector("[data-account-panel]");
  const accountLinks = Array.from(document.querySelectorAll("[data-open-account]"));
  const stepInput = wizard.querySelector('input[name="wizard_step"]');
  const wizardForm = wizard.querySelector("[data-style-wizard-form]");
  const tryOnLink = document.getElementById("try-on-link");
  const tryOnPagePanel = document.getElementById("try-on-panel");
  const tryOnPanel = document.querySelector("[data-virtual-try-on]");
  const tryOnSavedCalcePhotosSelect = tryOnPanel?.querySelector(
    "[data-vton-saved-calce-photos-select]",
  );
  const tryOnSavedCalcePhotoTooltip = tryOnPanel?.querySelector(
    "[data-vton-saved-calce-photo-tooltip]",
  );
  const tryOnSavedCalcePhotosStatus = tryOnPanel?.querySelector(
    "[data-vton-saved-calce-photos-status]",
  );
  const tryOnTabList = tryOnPanel?.querySelector('[role="tablist"][aria-label="Secciones del Probador"]');
  const tryOnTabButtons = Array.from(
    tryOnTabList?.querySelectorAll('[role="tab"][data-try-on-tab]') || [],
  );
  const tryOnTabPanels = Array.from(
    tryOnPanel?.querySelectorAll("[data-try-on-tab-panel]") || [],
  );
  const activateTryOnTab = (name, focus = false) => {
    const activeTab = tryOnTabButtons.find(tab => tab.dataset.tryOnTab === name);
    const activePanel = tryOnTabPanels.find(panel => panel.dataset.tryOnTabPanel === name);
    if (!activeTab || !activePanel) return;
    tryOnTabButtons.forEach(tab => {
      const selected = tab === activeTab;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
    });
    tryOnTabPanels.forEach(panel => {
      panel.hidden = panel !== activePanel;
    });
    if (focus) activeTab.focus();
  };
  if (tryOnTabList && tryOnTabButtons.length && tryOnTabPanels.length) {
    tryOnTabButtons.forEach(tab => {
      tab.addEventListener("click", () => activateTryOnTab(tab.dataset.tryOnTab));
    });
    tryOnTabList.addEventListener("keydown", event => {
      const currentIndex = tryOnTabButtons.indexOf(event.target);
      if (currentIndex < 0) return;
      let nextIndex;
      if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % tryOnTabButtons.length;
      else if (event.key === "ArrowLeft") {
        nextIndex = (currentIndex - 1 + tryOnTabButtons.length) % tryOnTabButtons.length;
      } else if (event.key === "Home") nextIndex = 0;
      else if (event.key === "End") nextIndex = tryOnTabButtons.length - 1;
      else return;
      event.preventDefault();
      activateTryOnTab(tryOnTabButtons[nextIndex].dataset.tryOnTab, true);
    });
    activateTryOnTab("store");
  }
  const tryOnProductSelect = tryOnPanel?.querySelector("[data-vton-product-select]");
  const tryOnProviderSelect = tryOnPanel?.querySelector("[data-vton-provider]");
  const tryOnProviderHelp = tryOnPanel?.querySelector("#vton-provider-help");
  const tryOnClosetProviderSelect = tryOnPanel?.querySelector(
    "[data-vton-closet-provider]",
  );
  const tryOnClosetProviderHelp = tryOnPanel?.querySelector(
    "[data-vton-closet-provider-help]",
  );
  const tryOnGoCartLink = tryOnPanel?.querySelector("[data-vton-open-cart-choice]");
  const tryOnCartChoiceDialog = tryOnPanel?.querySelector(
    "[data-vton-cart-choice-dialog]",
  );
  const tryOnPaymentChoiceDialog = tryOnPanel?.querySelector(
    "[data-vton-payment-choice-dialog]",
  );
  const tryOnPaymentYesButton = tryOnPanel?.querySelector(
    "[data-vton-payment-yes]",
  );
  const tryOnPaymentNoButton = tryOnPanel?.querySelector(
    "[data-vton-payment-no]",
  );
  const tryOnCatalogLink = document.getElementById("catalog-link");
  const tryOnCartChoiceList = tryOnPanel?.querySelector(
    "[data-vton-cart-choice-list]",
  );
  const tryOnCartChoiceEmpty = tryOnPanel?.querySelector(
    "[data-vton-cart-choice-empty]",
  );
  const tryOnCartChoiceStatus = tryOnPanel?.querySelector(
    "[data-vton-cart-choice-status]",
  );
  const tryOnCartChoiceConfirmButton = tryOnPanel?.querySelector(
    "[data-vton-cart-choice-confirm]",
  );
  const tryOnCartChoiceCloseButton = tryOnPanel?.querySelector(
    "[data-vton-cart-choice-close]",
  );
  const tryOnCartTotal = tryOnPanel?.querySelector("[data-vton-cart-total] strong");
  const tryOnGenderField = tryOnPanel?.querySelector("[data-vton-gender-field]");
  const tryOnGenderSelect = tryOnPanel?.querySelector("[data-vton-gender]");
  const tryOnClosetGenderField = tryOnPanel?.querySelector(
    "[data-vton-closet-gender-field]",
  );
  const tryOnClosetGenderSelect = tryOnPanel?.querySelector(
    "[data-vton-closet-gender]",
  );
  const tryOnProductList = tryOnPanel?.querySelector("[data-vton-product-list]");
  const tryOnGarmentTooltip = tryOnPanel?.querySelector("[data-vton-garment-tooltip]");
  const tryOnTooltipImage = tryOnPanel?.querySelector("[data-vton-tooltip-image]");
  const tryOnTooltipTitle = tryOnPanel?.querySelector("[data-vton-tooltip-title]");
  const tryOnPersonPreview = tryOnPanel?.querySelector("[data-vton-person-preview]");
  const tryOnClosetPersonPreview = tryOnPanel?.querySelector(
    "[data-vton-closet-person-preview]",
  );
  const tryOnClosetPersonEmpty = tryOnPanel?.querySelector(
    "[data-vton-closet-person-empty]",
  );
  const tryOnClosetPersonDropZone = tryOnPanel?.querySelector(
    "[data-vton-closet-person-drop-zone]",
  );
  const tryOnClosetPersonRemoveButton = tryOnPanel?.querySelector(
    "[data-vton-closet-person-remove]",
  );
  const tryOnClosetPersonActions = tryOnPanel?.querySelector(
    "[data-vton-closet-person-actions]",
  );
  const tryOnClosetPersonCamera = tryOnPanel?.querySelector(
    "[data-vton-closet-person-camera]",
  );
  const tryOnClosetPersonGallery = tryOnPanel?.querySelector(
    "[data-vton-closet-person-gallery]",
  );
  const tryOnRemovePhotoButton = tryOnPanel?.querySelector("[data-vton-photo-remove]");
  const tryOnPersonEmpty = tryOnPanel?.querySelector("[data-vton-person-empty]");
  const tryOnPhotoActions = tryOnPanel?.querySelector("[data-vton-photo-actions]");
  const tryOnCameraOpenButton = tryOnPanel?.querySelector("[data-vton-camera-open]");
  const tryOnCameraPanel = tryOnPanel?.querySelector("[data-vton-camera-panel]");
  const tryOnCameraVideo = tryOnPanel?.querySelector("[data-vton-camera-video]");
  const tryOnCameraCaptureButton = tryOnPanel?.querySelector("[data-vton-camera-capture]");
  const tryOnCameraCancelButton = tryOnPanel?.querySelector("[data-vton-camera-cancel]");
  const tryOnGalleryPhotoInput = tryOnPanel?.querySelector("[data-vton-gallery-photo]");
  const tryOnGenerateButton = tryOnPanel?.querySelector("[data-vton-generate]");
  const tryOnCustomGarmentCamera = tryOnPanel?.querySelector(
    "[data-vton-custom-garment-camera]",
  );
  const tryOnCustomGarmentGallery = tryOnPanel?.querySelector(
    "[data-vton-custom-garment-gallery]",
  );
  const tryOnCustomGarmentDropZone = tryOnPanel?.querySelector(
    "[data-vton-custom-garment-drop-zone]",
  );
  const tryOnCustomGarmentPreview = tryOnPanel?.querySelector(
    "[data-vton-custom-garment-preview]",
  );
  const tryOnCustomGarmentEmpty = tryOnPanel?.querySelector(
    "[data-vton-custom-garment-empty]",
  );
  const tryOnCustomGarmentActions = tryOnPanel?.querySelector(
    "[data-vton-custom-garment-actions]",
  );
  const tryOnCustomGarmentRemove = tryOnPanel?.querySelector(
    "[data-vton-custom-garment-remove]",
  );
  const tryOnCustomGarmentName = tryOnPanel?.querySelector(
    "[data-vton-custom-garment-name]",
  );
  const tryOnCustomGarmentSaveButton = tryOnPanel?.querySelector(
    "[data-vton-custom-garment-save]",
  );
  const tryOnCustomGarmentCategory = tryOnPanel?.querySelector(
    "[data-vton-custom-garment-category]",
  );
  const tryOnSavedClosetGarmentLists = Array.from(
    tryOnPanel?.querySelectorAll("[data-vton-saved-garments]") || [],
  );
  const tryOnClosetOutfitForm = tryOnPanel?.querySelector(
    "[data-vton-closet-outfit-form]",
  );
  const tryOnClosetOutfitName = tryOnPanel?.querySelector(
    "[data-vton-closet-outfit-name]",
  );
  const tryOnClosetOutfitGarments = tryOnPanel?.querySelector(
    "[data-vton-closet-outfit-garments]",
  );
  const tryOnClosetOutfitGarmentGroups = Array.from(
    tryOnPanel?.querySelectorAll("[data-vton-closet-outfit-options]") || [],
  );
  const tryOnClosetOutfitOccasion = tryOnPanel?.querySelector(
    "[data-vton-closet-outfit-occasion]",
  );
  const tryOnClosetOutfitWeather = tryOnPanel?.querySelector(
    "[data-vton-closet-outfit-weather]",
  );
  const tryOnClosetOutfitFolder = tryOnPanel?.querySelector(
    "[data-vton-closet-outfit-folder]",
  );
  const tryOnClosetOutfitStatus = tryOnPanel?.querySelector(
    "[data-vton-closet-outfit-status]",
  );
  const tryOnClosetOutfitSaveButton = tryOnPanel?.querySelector(
    "[data-vton-closet-outfit-save]",
  );
  const tryOnCustomGenerateButton = tryOnPanel?.querySelector(
    "[data-vton-custom-generate]",
  );
  const tryOnCustomStatus = tryOnPanel?.querySelector("[data-vton-custom-status]");
  const tryOnCustomResult = tryOnPanel?.querySelector("[data-vton-custom-result]");
  const tryOnCustomResultImage = tryOnPanel?.querySelector(
    "[data-vton-custom-result-image]",
  );
  const tryOnCustomResultStatus = tryOnPanel?.querySelector(
    "[data-vton-custom-result-status]",
  );
  const tryOnSaveOutfitButton = tryOnPanel?.querySelector(
    "[data-vton-save-outfit]",
  );
  const tryOnOpenSavedOutfitsButtons = Array.from(
    tryOnPanel?.querySelectorAll("[data-vton-open-saved-outfits]") || [],
  );
  const tryOnSavedOutfitCounts = Array.from(
    tryOnPanel?.querySelectorAll("[data-vton-saved-outfit-count]") || [],
  );
  const tryOnSaveOutfitDialog = tryOnPanel?.querySelector(
    "[data-vton-save-outfit-dialog]",
  );
  const tryOnSaveOutfitForm = tryOnPanel?.querySelector(
    "[data-vton-save-outfit-form]",
  );
  const tryOnSaveOutfitName = tryOnPanel?.querySelector(
    "[data-vton-save-outfit-form] [name=\"name\"]",
  );
  const tryOnSaveOutfitOccasion = tryOnPanel?.querySelector(
    "[data-vton-save-outfit-form] [name=\"occasion\"]",
  );
  const tryOnSaveOutfitWeather = tryOnPanel?.querySelector(
    "[data-vton-save-outfit-form] [name=\"weather\"]",
  );
  const tryOnSaveOutfitFolder = tryOnPanel?.querySelector(
    "[data-vton-save-outfit-folder]",
  );
  const tryOnSaveOutfitStatus = tryOnPanel?.querySelector(
    "[data-vton-save-outfit-status]",
  );
  const tryOnCreateFolderDialog = tryOnPanel?.querySelector(
    "[data-vton-create-folder-dialog]",
  );
  const tryOnCreateFolderForm = tryOnPanel?.querySelector(
    "[data-vton-create-folder-form]",
  );
  const tryOnCreateFolderName = tryOnPanel?.querySelector(
    "[data-vton-create-folder-form] [name=\"folder\"]",
  );
  const tryOnCreateFolderStatus = tryOnPanel?.querySelector(
    "[data-vton-create-folder-status]",
  );
  const tryOnCreateFolderButton = tryOnPanel?.querySelector(
    "[data-vton-create-folder-open]",
  );
  const tryOnSavedOutfitsDialog = tryOnPanel?.querySelector(
    "[data-vton-saved-outfits-dialog]",
  );
  const tryOnSavedOutfitsList = tryOnPanel?.querySelector(
    "[data-vton-saved-outfits-list]",
  );
  const tryOnSavedOutfitsEmpty = tryOnPanel?.querySelector(
    "[data-vton-saved-outfits-empty]",
  );
  const tryOnSavedOutfitsStatus = tryOnPanel?.querySelector(
    "[data-vton-saved-outfits-status]",
  );
  const tryOnSavedOutfitFolderFilter = tryOnPanel?.querySelector(
    "[data-vton-saved-outfit-filter-folder]",
  );
  const tryOnStatus = tryOnPanel?.querySelector("[data-vton-status]");
  const tryOnResult = tryOnPanel?.querySelector("[data-vton-result]");
  const tryOnResultImage = tryOnPanel?.querySelector("[data-vton-result-image]");
  const tryOnResultStatus = tryOnPanel?.querySelector("[data-vton-result-status]");
  const tryOnRecommendationCards = Array.from(
    tryOnPanel?.querySelectorAll("[data-try-on-recommendations-outfits] > .storefront-outfit") || [],
  );
  let activeTryOnRecommendations = [];
  let activeTryOnRecommendationPage = 0;
  const tryOnRecommendationsPerPage = 1;
  const showTryOnRecommendationPage = page => {
    if (!activeTryOnRecommendations.length) return;
    const pageCount = Math.ceil(
      activeTryOnRecommendations.length / tryOnRecommendationsPerPage,
    );
    activeTryOnRecommendationPage = (page + pageCount) % pageCount;
    const firstCard = activeTryOnRecommendationPage * tryOnRecommendationsPerPage;
    tryOnRecommendationCards.forEach(card => {
      const cardIndex = activeTryOnRecommendations.indexOf(card);
      const isActive = cardIndex >= firstCard
        && cardIndex < firstCard + tryOnRecommendationsPerPage;
      card.hidden = !isActive;
      card.setAttribute("aria-hidden", String(!isActive));
    });
  };
  if (tryOnRecommendationCards.length) {
    const shuffled = [...tryOnRecommendationCards];
    for (let index = shuffled.length - 1; index > 0; index -= 1) {
      const swapIndex = Math.floor(Math.random() * (index + 1));
      [shuffled[index], shuffled[swapIndex]] = [shuffled[swapIndex], shuffled[index]];
    }
    activeTryOnRecommendations = shuffled.slice(
      0,
      Math.min(tryOnRecommendationsPerPage * 2, shuffled.length),
    );
    showTryOnRecommendationPage(0);
  }
  tryOnPanel?.querySelector("[data-try-on-recommendations-previous]")
    ?.addEventListener("click", () => showTryOnRecommendationPage(activeTryOnRecommendationPage - 1));
  tryOnPanel?.querySelector("[data-try-on-recommendations-next]")
    ?.addEventListener("click", () => showTryOnRecommendationPage(activeTryOnRecommendationPage + 1));

  const tryOnProviderHelpText = {
    automatic: "Prueba en orden los proveedores configurados y compatibles con tus prendas.",
    rapidapi: "Usa Try on Clothes Pro directamente; no activa un proveedor alternativo.",
    datatobiz: "DataToBiz admite una sola prenda superior.",
    diffusion: "Try-On Diffusion procesa una prenda por solicitud; no combina prendas.",
    refiner: "Genera primero con Try on Clothes Pro y luego refina; ambas APIs deben estar activas.",
    vton4: "Virtual Try On 4 procesa una prenda por solicitud.",
    clothing_tryon: "Clothing Try-On API procesa una prenda superior, inferior o vestido por solicitud.",
  };
  const updateTryOnProviderHelp = (
    providerSelect,
    providerHelp,
    genderField,
  ) => {
    if (!providerSelect || !providerHelp) return;
    providerHelp.textContent = tryOnProviderHelpText[providerSelect.value]
      || tryOnProviderHelpText.automatic;
    if (genderField) genderField.hidden = providerSelect.value !== "refiner";
  };
  const updateStoreTryOnProviderHelp = () => updateTryOnProviderHelp(
    tryOnProviderSelect,
    tryOnProviderHelp,
    tryOnGenderField,
  );
  const updateClosetTryOnProviderHelp = () => updateTryOnProviderHelp(
    tryOnClosetProviderSelect,
    tryOnClosetProviderHelp,
    tryOnClosetGenderField,
  );
  tryOnProviderSelect?.addEventListener("change", updateStoreTryOnProviderHelp);
  tryOnClosetProviderSelect?.addEventListener("change", updateClosetTryOnProviderHelp);
  updateStoreTryOnProviderHelp();
  updateClosetTryOnProviderHelp();
  const paletteStorageKey = "matices-wizard-palette";
  const calcePhotoBucket = "user-profile-photos";
  const rememberedPhotoEnabledKey = "matices-photo-remember-enabled";
  const rememberedPhotoDatabase = "matices-local-data";
  const rememberedPhotoStore = "photos";
  const maxRememberedPhotoSize = 10 * 1024 * 1024;
  const tryOnPhotoSessionKey = "calce-try-on-photo-key";
  const tuCalcePhotoSessionKey = "calce-tu-calce-photo-key";
  const tryOnPhotoLifetime = 60 * 60 * 1000;
  let currentPalette = [];
  let savedCalcePhotos = [];
  let savedCalcePhotosLoadPromise = null;
  let currentStep = 1;
  const changedWizardSteps = new Set();
  let selectedPhoto = null;
  let selectedTuCalcePhoto = null;
  let closetPersonPhotoOverride = null;
  let closetPersonPhotoOverrideActive = false;
  let customGarmentFile = null;
  let customGarmentSavedId = null;
  let customGarmentPreviewUrl = null;
  let customGarmentSaveInProgress = false;
  let savedClosetGarments = [];
  const savedClosetGarmentImageUrls = new Map();
  let tryOnPhotoDismissed = false;
  let tryOnPhotoSelectionMade = false;
  let cameraStream = null;
  let tryOnCameraStream = null;
  let tryOnPageInitialized = false;
  let tryOnPersonObjectUrl;
  let tryOnClosetPersonObjectUrl;
  let tryOnProductsController;
  let tryOnRequestController;
  let tryOnCartProducts = [];
  const getClosetPersonPhoto = () => (
    closetPersonPhotoOverrideActive
      ? closetPersonPhotoOverride
      : selectedTuCalcePhoto
  );
  const hasClosetPersonPhoto = () => Boolean(
    getClosetPersonPhoto()
    && (closetPersonPhotoOverrideActive || tryOnPhotoSelectionMade)
  );
  const selectedTryOnCartUrls = new Set();
  let tryOnCartChoicesInitialized = false;
  const tryOnCurrency = new Intl.NumberFormat("es-CL", {
    style: "currency",
    currency: "CLP",
    maximumFractionDigits: 0,
  });
  const isValidTryOnCartQuantity = product =>
    Number.isSafeInteger(product.quantity) && product.quantity > 0;
  const updateCustomTryOnButton = () => {
    if (tryOnCustomGenerateButton) {
      tryOnCustomGenerateButton.disabled = (
        !hasClosetPersonPhoto()
        || !customGarmentFile
      );
    }
    if (tryOnCustomGarmentSaveButton) {
      tryOnCustomGarmentSaveButton.disabled = (
        !customGarmentFile
        || Boolean(customGarmentSavedId)
        || customGarmentSaveInProgress
      );
    }
    if (tryOnCustomGarmentName) {
      tryOnCustomGarmentName.disabled = (
        Boolean(customGarmentSavedId) || customGarmentSaveInProgress
      );
    }
  };
  const selectedClosetOutfitGarmentIds = () => Array.from(
    tryOnClosetOutfitGarments?.querySelectorAll(
      '.closet-outfit-garment-option[aria-pressed="true"]',
    ) || [],
    option => option.dataset.garmentId,
  );
  const updateClosetOutfitSaveButton = () => {
    if (tryOnClosetOutfitSaveButton) {
      tryOnClosetOutfitSaveButton.disabled =
        selectedClosetOutfitGarmentIds().length === 0;
    }
  };
  const setClosetOutfitGarmentSelection = garmentIds => {
    const selectedGarmentIds = new Set(garmentIds);
    tryOnClosetOutfitGarments
      ?.querySelectorAll(".closet-outfit-garment-option")
      .forEach(option => {
        option.setAttribute(
          "aria-pressed",
          String(selectedGarmentIds.has(option.dataset.garmentId)),
        );
      });
    updateClosetOutfitSaveButton();
  };
  let calcePhotoSaveSucceeded = false;
  const resetCalcePhotoSaveForm = () => {
    if (calcePhotoNameInput) calcePhotoNameInput.value = "";
    if (calcePhotoSaveStatus) calcePhotoSaveStatus.textContent = "";
    if (saveCalcePhotoButton) saveCalcePhotoButton.disabled = false;
    calcePhotoSaveSucceeded = false;
  };

  const selectedTryOnProductOptions = () => Array.from(
    tryOnProductSelect?.selectedOptions || [],
  ).filter(option => option.value);
  const updateTryOnSaveOutfitButton = () => {
    if (tryOnSaveOutfitButton) {
      tryOnSaveOutfitButton.disabled = selectedTryOnProductOptions().length === 0;
    }
  };

  const savedOutfitsStorageKey = "calce-saved-outfits";
  const savedOutfitFoldersStorageKey = "calce-saved-outfit-folders";
  const normalizeSavedOutfitProduct = product => {
    if (!product || typeof product.product_url !== "string") return null;
    let productUrl;
    try {
      productUrl = new URL(product.product_url);
    } catch (error) {
      if (error instanceof TypeError) return null;
      throw error;
    }
    if (!["http:", "https:"].includes(productUrl.protocol)) return null;

    let imageUrl = "";
    if (typeof product.image_url === "string" && product.image_url) {
      try {
        const parsedImageUrl = new URL(product.image_url);
        if (parsedImageUrl.protocol === "https:") imageUrl = parsedImageUrl.href;
      } catch (error) {
        if (!(error instanceof TypeError)) throw error;
      }
    }
    return {
      product_url: productUrl.href,
      image_url: imageUrl,
      store: typeof product.store === "string" ? product.store : "",
      brand: typeof product.brand === "string" ? product.brand : "",
      title: typeof product.title === "string" ? product.title : "Prenda guardada",
      size: typeof product.size === "string" ? product.size : "",
      selected_size: typeof product.selected_size === "string"
        ? product.selected_size
        : "",
      quantity: Number.isSafeInteger(product.quantity) && product.quantity > 0
        ? product.quantity
        : 1,
      price_clp: Number.isFinite(product.price_clp) ? product.price_clp : null,
      category: typeof product.category === "string" ? product.category : "",
    };
  };
  const normalizeSavedOutfitGarment = garment => {
    if (
      !garment
      || typeof garment.id !== "string"
      || !garment.id
      || typeof garment.name !== "string"
      || !["upper_body", "lower_body", "dresses"].includes(garment.category)
    ) return null;
    const name = garment.name.trim().slice(0, 60);
    if (!name) return null;
    return { id: garment.id, name, category: garment.category };
  };
  const normalizeSavedOutfit = outfit => {
    if (
      !outfit
      || typeof outfit.id !== "string"
      || typeof outfit.name !== "string"
      || (!Array.isArray(outfit.products) && !Array.isArray(outfit.garments))
    ) return null;
    const products = (Array.isArray(outfit.products) ? outfit.products : [])
      .map(normalizeSavedOutfitProduct)
      .filter(Boolean);
    const garments = (Array.isArray(outfit.garments) ? outfit.garments : [])
      .map(normalizeSavedOutfitGarment)
      .filter(Boolean);
    const validClosetOutfit = Array.isArray(outfit.garments)
      && outfit.garments.length > 0
      && garments.length === outfit.garments.length
      && new Set(garments.map(garment => garment.id)).size === garments.length;
    const name = outfit.name.trim().slice(0, 60);
    if (!name || (!products.length && !validClosetOutfit)) return null;
    const allowedOccasions = new Set(["general", "trabajo", "evento", "casual"]);
    const allowedWeather = new Set(["general", "frio", "templado", "calido"]);
    const folder = typeof outfit.folder === "string"
      ? outfit.folder.trim().slice(0, 40)
      : "";
    return {
      id: outfit.id,
      name,
      saved_at: typeof outfit.saved_at === "string" ? outfit.saved_at : "",
      occasion: allowedOccasions.has(outfit.occasion)
        ? outfit.occasion
        : "general",
      weather: allowedWeather.has(outfit.weather)
        ? outfit.weather
        : "general",
      folder: savedOutfitFolders.includes(folder) ? folder : "",
      products,
      garments: validClosetOutfit ? garments : [],
    };
  };
  const reportSavedOutfitError = (message, error) => {
    if (tryOnSaveOutfitStatus) tryOnSaveOutfitStatus.textContent = message;
    if (tryOnClosetOutfitStatus) tryOnClosetOutfitStatus.textContent = message;
    if (tryOnCreateFolderStatus) tryOnCreateFolderStatus.textContent = message;
    if (tryOnSavedOutfitsStatus) tryOnSavedOutfitsStatus.textContent = message;
    if (tryOnStatus) tryOnStatus.textContent = message;
    console.error(message, error);
  };
  const normalizeSavedOutfitFolderName = name =>
    typeof name === "string" ? name.trim().slice(0, 40) : "";
  const readSavedOutfitFolders = () => {
    try {
      const saved = localStorage.getItem(savedOutfitFoldersStorageKey);
      if (!saved) return [];
      const parsed = JSON.parse(saved);
      if (!Array.isArray(parsed)) {
        throw new TypeError("Las carpetas guardadas no tienen el formato esperado.");
      }
      const seen = new Set();
      return parsed.flatMap(entry => {
        const name = normalizeSavedOutfitFolderName(entry);
        const key = name.toLocaleLowerCase("es-CL");
        if (!name || seen.has(key)) return [];
        seen.add(key);
        return [name];
      });
    } catch (error) {
      reportSavedOutfitError(
        "No se pudieron leer las carpetas guardadas en este navegador.",
        error,
      );
      return [];
    }
  };
  let savedOutfitFolders = readSavedOutfitFolders();
  const persistSavedOutfitFolders = nextFolders => {
    try {
      localStorage.setItem(
        savedOutfitFoldersStorageKey,
        JSON.stringify(nextFolders),
      );
    } catch (error) {
      reportSavedOutfitError(
        "No se pudieron guardar las carpetas. Revisa el espacio disponible en este navegador.",
        error,
      );
      return false;
    }
    savedOutfitFolders = nextFolders;
    return true;
  };
  const readSavedOutfits = () => {
    try {
      const saved = localStorage.getItem(savedOutfitsStorageKey);
      if (!saved) return [];
      const parsed = JSON.parse(saved);
      if (!Array.isArray(parsed)) {
        throw new TypeError("Los conjuntos guardados no tienen el formato esperado.");
      }
      const outfits = parsed.map(normalizeSavedOutfit).filter(Boolean);
      if (outfits.length !== parsed.length) {
        console.warn("Se omitieron conjuntos guardados con datos incompletos.");
      }
      return outfits;
    } catch (error) {
      reportSavedOutfitError(
        "No se pudieron leer los conjuntos guardados en este navegador.",
        error,
      );
      return [];
    }
  };
  let savedOutfits = readSavedOutfits();
  let selectedClosetOutfitFolderValue = "";
  const updateSavedOutfitFolderOptions = () => {
    if (tryOnSaveOutfitFolder) {
      const selectedFolder = tryOnSaveOutfitFolder.value;
      const options = [new Option("Sin carpeta", "")];
      savedOutfitFolders.forEach(folder => {
        options.push(new Option(folder, folder));
      });
      tryOnSaveOutfitFolder.replaceChildren(...options);
      tryOnSaveOutfitFolder.value = savedOutfitFolders.includes(selectedFolder)
        ? selectedFolder
        : "";
    }
    if (tryOnClosetOutfitFolder) {
      const selectedFolder = tryOnClosetOutfitFolder.value;
      const options = [new Option("Sin carpeta", "")];
      savedOutfitFolders.forEach(folder => {
        options.push(new Option(folder, folder));
      });
      const createFolderOption = new Option("+ Crear carpeta", "");
      createFolderOption.dataset.action = "create-folder";
      options.push(createFolderOption);
      tryOnClosetOutfitFolder.replaceChildren(...options);
      tryOnClosetOutfitFolder.value = savedOutfitFolders.includes(selectedFolder)
        ? selectedFolder
        : "";
      selectedClosetOutfitFolderValue = tryOnClosetOutfitFolder.value;
    }
    if (tryOnSavedOutfitFolderFilter) {
      const selectedFolder = tryOnSavedOutfitFolderFilter.value;
      const options = [
        new Option("Todas las carpetas", "todos"),
        ...savedOutfitFolders.map(folder => new Option(folder, folder)),
      ];
      tryOnSavedOutfitFolderFilter.replaceChildren(...options);
      tryOnSavedOutfitFolderFilter.value = (
        selectedFolder === "todos"
        || savedOutfitFolders.includes(selectedFolder)
      ) ? selectedFolder : "todos";
    }
  };
  const updateSavedOutfitCount = () => {
    tryOnSavedOutfitCounts.forEach(count => {
      count.textContent = String(savedOutfits.length);
    });
  };
  const persistSavedOutfits = nextOutfits => {
    try {
      localStorage.setItem(savedOutfitsStorageKey, JSON.stringify(nextOutfits));
    } catch (error) {
      reportSavedOutfitError(
        "No se pudieron guardar los conjuntos. Revisa el espacio disponible en este navegador.",
        error,
      );
      return false;
    }
    savedOutfits = nextOutfits;
    updateSavedOutfitCount();
    return true;
  };
  const renderSavedOutfits = () => {
    if (!tryOnSavedOutfitsList) return;
    updateSavedOutfitFolderOptions();
    tryOnSavedOutfitsList.replaceChildren();
    const folderFilter = tryOnSavedOutfitFolderFilter?.value ?? "todos";
    const occasionLabels = {
      general: "Uso general",
      trabajo: "Trabajo",
      evento: "Eventos",
      casual: "Salida casual",
    };
    const weatherLabels = {
      general: "Todos los climas",
      frio: "Días fríos",
      templado: "Clima templado",
      calido: "Clima cálido",
    };
    const garmentCategoryLabels = {
      upper_body: "Prenda Superior",
      lower_body: "Prenda Inferior",
      dresses: "Prenda Completa",
    };
    const filteredOutfits = savedOutfits.filter(outfit =>
      folderFilter === "todos" || outfit.folder === folderFilter,
    );
    filteredOutfits.forEach(outfit => {
      const card = document.createElement("article");
      card.className = "saved-outfit-card";
      const title = document.createElement("h3");
      title.textContent = outfit.name;
      const tags = document.createElement("div");
      tags.className = "saved-outfit-tags";
      [
        outfit.garments.length ? "Mis Prendas" : "",
        occasionLabels[outfit.occasion],
        weatherLabels[outfit.weather],
        outfit.folder,
      ]
        .filter(Boolean)
        .forEach(label => {
          const tag = document.createElement("span");
          tag.className = "saved-outfit-tag";
          tag.textContent = label;
          tags.append(tag);
        });
      const savedAt = document.createElement("p");
      const savedDate = new Date(outfit.saved_at);
      const pieceCount = outfit.products.length || outfit.garments.length;
      savedAt.textContent = Number.isNaN(savedDate.getTime())
        ? `${pieceCount} ${pieceCount === 1 ? "prenda" : "prendas"}`
        : `Guardado el ${savedDate.toLocaleDateString("es-CL")} · ${pieceCount} ${pieceCount === 1 ? "prenda" : "prendas"}`;
      const products = document.createElement("ul");
      const savedPieces = outfit.garments.length
        ? outfit.garments.map(garment => ({
          label: garmentCategoryLabels[garment.category],
          name: garment.name,
        }))
        : outfit.products.map(product => ({
          label: [product.store, product.brand].filter(Boolean).join(" · "),
          name: product.title,
        }));
      savedPieces.forEach(piece => {
        const productItem = document.createElement("li");
        productItem.textContent = [piece.label, piece.name]
          .filter(Boolean)
          .join(": ");
        products.append(productItem);
      });
      const actions = document.createElement("div");
      actions.className = "saved-outfit-card-actions";
      const loadButton = document.createElement("button");
      loadButton.className = "matices-button matices-button-primary";
      loadButton.type = "button";
      loadButton.textContent = "Cargar conjunto";
      loadButton.addEventListener("click", async () => {
        loadButton.disabled = true;
        try {
          if (outfit.garments.length) {
            const missingGarment = outfit.garments.some(
              garment => !savedClosetGarments.some(item => item.id === garment.id),
            );
            if (missingGarment) {
              throw new Error("Falta una prenda guardada de este conjunto.");
            }
            const selectedGarmentIds = new Set(
              outfit.garments.map(garment => garment.id),
            );
            setClosetOutfitGarmentSelection(selectedGarmentIds);
            activateTryOnTab("closet");
            tryOnSavedOutfitsDialog?.close();
            if (tryOnClosetOutfitStatus) {
              tryOnClosetOutfitStatus.textContent =
                `Se cargó el conjunto «${outfit.name}» para editarlo.`;
            }
            return;
          }
          sessionStorage.setItem(
            catalogSelectionStorageKey,
            JSON.stringify(outfit.products),
          );
          await loadInitialTryOnProducts();
          const selectedUrls = new Set(
            outfit.products.map(product => product.product_url),
          );
          const availableUrls = new Set(
            Array.from(tryOnProductSelect?.options || [], option => option.value),
          );
          const loadedUrls = Array.from(selectedUrls)
            .filter(productUrl => availableUrls.has(productUrl));
          if (!loadedUrls.length) {
            throw new Error("No se pudieron recuperar las prendas de este conjunto.");
          }
          const loadedSelection = new Set(loadedUrls);
          Array.from(tryOnProductSelect.options).forEach(option => {
            option.selected = loadedSelection.has(option.value);
          });
          tryOnProductList?.querySelectorAll("[data-vton-product-option]")
            .forEach(button => {
              button.setAttribute(
                "aria-pressed",
                String(loadedSelection.has(button.dataset.productUrl)),
              );
            });
          tryOnProductSelect.dispatchEvent(new Event("change", { bubbles: true }));
          selectedTryOnCartUrls.clear();
          loadedUrls.forEach(productUrl => selectedTryOnCartUrls.add(productUrl));
          tryOnCartChoicesInitialized = true;
          updateTryOnCartChoiceConfirmation();
          if (tryOnCartChoiceDialog?.open) renderTryOnCartChoices();
          tryOnSavedOutfitsDialog?.close();
          if (tryOnStatus) {
            tryOnStatus.textContent = `Se cargó el conjunto «${outfit.name}».`;
          }
        } catch (error) {
          reportSavedOutfitError(
            "No se pudo cargar el conjunto. Inténtalo nuevamente.",
            error,
          );
        } finally {
          loadButton.disabled = false;
        }
      });
      const deleteButton = document.createElement("button");
      deleteButton.className = "matices-button saved-outfit-delete";
      deleteButton.type = "button";
      deleteButton.textContent = "Eliminar";
      deleteButton.addEventListener("click", () => {
        const nextOutfits = savedOutfits.filter(item => item.id !== outfit.id);
        if (!persistSavedOutfits(nextOutfits)) return;
        renderSavedOutfits();
        if (tryOnSavedOutfitsStatus) {
          tryOnSavedOutfitsStatus.textContent = `Se eliminó «${outfit.name}».`;
        }
      });
      actions.append(loadButton, deleteButton);
      card.append(title, tags, savedAt, products, actions);
      tryOnSavedOutfitsList.append(card);
    });
    if (tryOnSavedOutfitsEmpty) {
      tryOnSavedOutfitsEmpty.hidden = filteredOutfits.length > 0;
      tryOnSavedOutfitsEmpty.textContent = savedOutfits.length === 0
        ? "Aún no has guardado conjuntos. Guárdalos desde Tienda o créalos con tus prendas."
        : "No hay conjuntos que coincidan con los filtros seleccionados.";
    }
  };
  updateSavedOutfitCount();

  const updateTryOnCartTotal = () => {
    if (!tryOnCartTotal) return;
    const selectedProducts = tryOnCartProducts.filter(
      product => selectedTryOnCartUrls.has(product.product_url),
    );
    if (selectedProducts.some(
      product => product.store === "Paris" && !isValidTryOnCartQuantity(product),
    )) {
      tryOnCartTotal.textContent = "Revisa cantidades";
      return;
    }
    if (selectedProducts.some(
      product => !Number.isFinite(product.price_clp) || product.price_clp < 0,
    )) {
      tryOnCartTotal.textContent = "No disponible";
      return;
    }
    const priceTotal = selectedProducts.reduce(
      (total, product) => total + product.price_clp * (product.quantity || 1),
      0,
    );
    tryOnCartTotal.textContent = tryOnCurrency.format(priceTotal);
  };

  const updateTryOnCartLink = () => {
    if (!tryOnGoCartLink) return;
    const disabled = tryOnCartProducts.length === 0;
    tryOnGoCartLink.setAttribute("aria-disabled", String(disabled));
    tryOnGoCartLink.tabIndex = disabled ? -1 : 0;
  };
  updateTryOnCartLink();

  const updateTryOnCartChoiceConfirmation = () => {
    const selectedProducts = tryOnCartProducts.filter(
      product => selectedTryOnCartUrls.has(product.product_url),
    );
    if (tryOnCartChoiceConfirmButton) {
      tryOnCartChoiceConfirmButton.disabled = selectedProducts.length === 0
        || selectedProducts.some(
          product => product.store === "Paris" && !isValidTryOnCartQuantity(product),
        );
    }
    updateTryOnCartTotal();
  };

  const renderTryOnCartChoices = () => {
    if (!tryOnCartChoiceList) return;
    tryOnCartChoiceList.replaceChildren();
    tryOnCartProducts.forEach(product => {
      const choice = document.createElement("div");
      choice.className = "try-on-cart-choice";
      choice.dataset.productUrl = product.product_url;
      const selection = document.createElement("label");
      selection.className = "try-on-cart-choice-selection";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.value = product.product_url;
      checkbox.checked = selectedTryOnCartUrls.has(product.product_url);
      checkbox.setAttribute(
        "aria-label",
        `Agregar ${product.title || "prenda"} al carrito`,
      );
      checkbox.addEventListener("change", () => {
        if (checkbox.checked) {
          selectedTryOnCartUrls.add(product.product_url);
        } else {
          selectedTryOnCartUrls.delete(product.product_url);
        }
        if (tryOnCartChoiceStatus) tryOnCartChoiceStatus.textContent = "";
        updateTryOnCartChoiceConfirmation();
      });

      const image = document.createElement("img");
      image.alt = `Imagen referencial de ${product.title || "prenda"}`;
      image.loading = "lazy";
      image.src = typeof product.image_url === "string"
        && product.image_url.startsWith("https://")
        ? product.image_url
        : "/assets/calce-isotipo.png";

      const details = document.createElement("span");
      details.className = "try-on-cart-choice-details";
      const title = document.createElement("strong");
      title.textContent = product.title || "Prenda";
      const metadata = document.createElement("span");
      const size = product.store === "Vestua"
        ? product.size
        : product.selected_size;
      metadata.textContent = [
        product.store,
        product.brand,
        size ? `Talla ${size}` : "",
      ].filter(Boolean).join(" · ");
      const price = document.createElement("span");
      price.className = "try-on-cart-choice-price";
      price.textContent = Number.isFinite(product.price_clp)
        ? tryOnCurrency.format(product.price_clp)
        : "Precio no disponible";
      details.append(title, metadata, price);
      selection.append(checkbox, image, details);
      choice.append(selection);
      choice.classList.add("has-quantity");
      const quantityLabel = document.createElement("label");
      quantityLabel.className = "try-on-cart-choice-quantity";
      const quantityCaption = document.createElement("span");
      quantityCaption.textContent = "Cantidad a llevar";
      const quantityInput = document.createElement("input");
      quantityInput.type = "number";
      quantityInput.min = "1";
      quantityInput.step = "1";
      quantityInput.inputMode = "numeric";
      quantityInput.setAttribute(
        "aria-label",
        `Cantidad a llevar de ${product.title || "la prenda"}`,
      );
      quantityInput.readOnly = product.store !== "Paris";
      const quantity = isValidTryOnCartQuantity(product) ? product.quantity : 1;
      product.quantity = quantity;
      quantityInput.value = String(quantity);
      if (product.store === "Paris") {
        quantityInput.dataset.tryOnCartQuantity = "";
        quantityInput.dataset.productUrl = product.product_url;
        quantityInput.addEventListener("input", () => {
          const nextQuantity = Number(quantityInput.value);
          const isValid = Number.isSafeInteger(nextQuantity) && nextQuantity > 0;
          quantityInput.setAttribute("aria-invalid", String(!isValid));
          product.quantity = isValid ? nextQuantity : null;
          if (tryOnCartChoiceStatus) {
            tryOnCartChoiceStatus.textContent = isValid
              ? ""
              : "Indica una cantidad válida (mínimo 1) para las prendas de Paris.";
          }
          updateTryOnCartChoiceConfirmation();
        });
      }
      quantityLabel.append(quantityCaption, quantityInput);
      choice.append(quantityLabel);
      tryOnCartChoiceList.append(choice);
    });
    if (tryOnCartChoiceEmpty) {
      tryOnCartChoiceEmpty.hidden = tryOnCartProducts.length > 0;
    }
    if (tryOnCartChoiceStatus) tryOnCartChoiceStatus.textContent = "";
    updateTryOnCartChoiceConfirmation();
  };

  tryOnGoCartLink?.addEventListener("click", event => {
    event.preventDefault();
    if (!tryOnCartProducts.length) return;
    renderTryOnCartChoices();
    if (tryOnCartChoiceDialog && !tryOnCartChoiceDialog.open) {
      tryOnCartChoiceDialog.showModal();
    }
  });

  tryOnCartChoiceCloseButton?.addEventListener(
    "click",
    () => tryOnCartChoiceDialog?.close(),
  );
  tryOnCartChoiceDialog?.addEventListener("click", event => {
    if (event.target === tryOnCartChoiceDialog) tryOnCartChoiceDialog.close();
  });
  tryOnCartChoiceConfirmButton?.addEventListener("click", () => {
    const selectedTryOnProducts = tryOnCartProducts.filter(
      product => selectedTryOnCartUrls.has(product.product_url),
    );
    if (!selectedTryOnProducts.length) {
      if (tryOnCartChoiceStatus) {
        tryOnCartChoiceStatus.textContent = "Selecciona al menos una prenda.";
      }
      return;
    }
    const productMissingQuantity = selectedTryOnProducts.find(
      product => product.store === "Paris" && !isValidTryOnCartQuantity(product),
    );
    if (productMissingQuantity) {
      if (tryOnCartChoiceStatus) {
        tryOnCartChoiceStatus.textContent =
          `Indica una cantidad válida para ${productMissingQuantity.title || "la prenda"}.`;
      }
      tryOnCartChoiceList
        ?.querySelectorAll("[data-try-on-cart-quantity]")
        .forEach(input => {
          if (input.dataset.productUrl === productMissingQuantity.product_url) {
            input.focus();
          }
        });
      return;
    }
    const selectedProducts = selectedTryOnProducts.map(product => ({
      ...product,
      size: product.store === "Vestua"
        ? typeof product.size === "string" ? product.size : ""
        : product.selected_size || "",
      quantity: Number.isSafeInteger(product.quantity) && product.quantity > 0
        ? product.quantity
        : 1,
    }));
    const productMissingSize = selectedProducts.find(
      product => product.store !== "Vestua" &&
        !(typeof product.size === "string" && product.size.trim()),
    );
    if (productMissingSize) {
      if (tryOnCartChoiceStatus) {
        tryOnCartChoiceStatus.textContent =
          `Indica la talla de ${productMissingSize.title || "la prenda"} en Catálogo.`;
      }
      return;
    }
    const detail = { products: selectedProducts };
    window.dispatchEvent(new CustomEvent("calce:add-to-cart", { detail }));
    if (detail.invalidCount) {
      if (tryOnCartChoiceStatus) {
        tryOnCartChoiceStatus.textContent =
          "No se pudieron validar algunas prendas. Vuelve a seleccionarlas desde Catálogo.";
      }
      return;
    }
    if (!detail.saved) {
      if (tryOnCartChoiceStatus) {
        tryOnCartChoiceStatus.textContent =
          "No se pudieron guardar las prendas en el carrito.";
      }
      return;
    }
    if (!clearSelectedCatalogGarments()) {
      if (tryOnCartChoiceStatus) {
        tryOnCartChoiceStatus.textContent =
          "Las prendas se guardaron, pero no se pudo reiniciar la selección del Catálogo.";
      }
      return;
    }
    tryOnCartChoiceDialog?.close();
    tryOnPaymentChoiceDialog?.showModal();
  });

  tryOnPaymentYesButton?.addEventListener("click", () => {
    window.location.assign(tryOnGoCartLink?.href || "/?view=cart");
  });
  tryOnPaymentNoButton?.addEventListener("click", () => {
    window.location.assign(tryOnCatalogLink?.href || "/?view=catalog");
  });

  const setStatus = message => {
    status.textContent = message;
  };

  tryOnTooltipImage?.addEventListener("error", () => {
    tryOnTooltipImage.hidden = true;
    tryOnTooltipTitle.textContent = "Imagen no disponible";
  });

  const syncTryOnPhoto = () => {
    if (tryOnPersonObjectUrl) URL.revokeObjectURL(tryOnPersonObjectUrl);
    if (tryOnClosetPersonObjectUrl) URL.revokeObjectURL(tryOnClosetPersonObjectUrl);
    tryOnPersonObjectUrl = null;
    tryOnClosetPersonObjectUrl = null;
    const photoForTryOn = selectedPhoto
      && !tryOnPhotoDismissed
      && tryOnPhotoSelectionMade
      ? selectedPhoto
      : null;
    if (photoForTryOn) {
      tryOnPersonObjectUrl = URL.createObjectURL(photoForTryOn);
      tryOnPersonPreview.src = tryOnPersonObjectUrl;
      tryOnPersonPreview.hidden = false;
      tryOnPersonEmpty.hidden = true;
      if (tryOnPhotoActions) tryOnPhotoActions.hidden = true;
      if (tryOnRemovePhotoButton) tryOnRemovePhotoButton.hidden = false;
      if (tryOnGenerateButton) {
        tryOnGenerateButton.disabled = selectedTryOnProductOptions().length === 0;
      }
    } else {
      tryOnPersonPreview.hidden = true;
      tryOnPersonPreview.removeAttribute("src");
      tryOnPersonEmpty.hidden = false;
      if (tryOnPhotoActions) tryOnPhotoActions.hidden = false;
      if (tryOnRemovePhotoButton) tryOnRemovePhotoButton.hidden = true;
      if (tryOnGenerateButton) tryOnGenerateButton.disabled = true;
    }
    const closetPersonPhoto = getClosetPersonPhoto();
    const closetPhotoForTryOn = closetPersonPhoto
      && (closetPersonPhotoOverrideActive || tryOnPhotoSelectionMade)
      ? closetPersonPhoto
      : null;
    if (closetPhotoForTryOn) {
      tryOnClosetPersonObjectUrl = URL.createObjectURL(closetPhotoForTryOn);
      if (tryOnClosetPersonPreview) {
        tryOnClosetPersonPreview.src = tryOnClosetPersonObjectUrl;
        tryOnClosetPersonPreview.hidden = false;
      }
      if (tryOnClosetPersonEmpty) tryOnClosetPersonEmpty.hidden = true;
      if (tryOnClosetPersonActions) tryOnClosetPersonActions.hidden = true;
      if (tryOnClosetPersonRemoveButton) {
        tryOnClosetPersonRemoveButton.hidden = false;
      }
    } else {
      if (tryOnClosetPersonPreview) {
        tryOnClosetPersonPreview.hidden = true;
        tryOnClosetPersonPreview.removeAttribute("src");
      }
      if (tryOnClosetPersonEmpty) tryOnClosetPersonEmpty.hidden = false;
      if (tryOnClosetPersonActions) tryOnClosetPersonActions.hidden = false;
      if (tryOnClosetPersonRemoveButton) {
        tryOnClosetPersonRemoveButton.hidden = true;
      }
    }
    updateCustomTryOnButton();
  };

  const hideTryOnGarmentTooltip = (
    tooltip = tryOnGarmentTooltip,
    image = tryOnTooltipImage,
    titleElement = tryOnTooltipTitle,
  ) => {
    if (!tooltip || !image || !titleElement) return;
    tooltip.hidden = true;
    image.removeAttribute("src");
    titleElement.textContent = "";
  };

  const showTryOnGarmentTooltip = (
    button,
    x,
    y,
    tooltip = tryOnGarmentTooltip,
    image = tryOnTooltipImage,
    titleElement = tryOnTooltipTitle,
  ) => {
    const imageUrl = button.dataset.imageUrl;
    if (
      !imageUrl
      || !tooltip
      || !image
      || !titleElement
    ) return;

    const title = button.dataset.title || button.textContent.trim();
    image.hidden = false;
    image.alt = title;
    image.src = imageUrl;
    titleElement.textContent = title;
    tooltip.hidden = false;

    const bounds = tooltip.getBoundingClientRect();
    const left = Math.max(
      12,
      Math.min(x + 16, window.innerWidth - bounds.width - 12),
    );
    const top = Math.max(
      12,
      Math.min(y + 16, window.innerHeight - bounds.height - 12),
    );
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;
  };

  document.addEventListener("pointermove", event => {
    const target = event.target instanceof Element ? event.target : null;
    if (
      tryOnGarmentTooltip &&
      !tryOnGarmentTooltip.hidden &&
      !target?.closest(
        ".try-on-product-row, [data-try-on-recommendations-outfits] .catalog-product-link",
      )
    ) {
      hideTryOnGarmentTooltip();
    }
  });

  tryOnRecommendationCards.forEach(card => {
    card.querySelectorAll(".catalog-product-link").forEach(imageLink => {
      const image = imageLink.querySelector(".catalog-image");
      const productCard = imageLink.closest(".catalog-item");
      const title = productCard?.querySelector(".catalog-item-info h3")
        ?.textContent.trim();
      if (!image || !title) return;

      imageLink.dataset.imageUrl = image.currentSrc || image.src;
      imageLink.dataset.title = title;
      imageLink.setAttribute("aria-describedby", "vton-garment-tooltip");
      imageLink.addEventListener("pointerenter", event => {
        showTryOnGarmentTooltip(imageLink, event.clientX, event.clientY);
      });
      imageLink.addEventListener("pointermove", event => {
        showTryOnGarmentTooltip(imageLink, event.clientX, event.clientY);
      });
      imageLink.addEventListener("pointerleave", hideTryOnGarmentTooltip);
      imageLink.addEventListener("focus", () => {
        const bounds = imageLink.getBoundingClientRect();
        showTryOnGarmentTooltip(imageLink, bounds.right, bounds.top);
      });
      imageLink.addEventListener("blur", hideTryOnGarmentTooltip);
    });
  });

  const renderTryOnProductOptions = (catalogProducts, emptyMessage) => {
    hideTryOnGarmentTooltip();
    const productsByUrl = new Map(
      readSelectedCatalogGarments().map(product => [product.product_url, product]),
    );
    catalogProducts.forEach(product => {
      if (!product.product_url) return;
      productsByUrl.set(product.product_url, {
        ...productsByUrl.get(product.product_url),
        ...product,
      });
    });
    const products = Array.from(productsByUrl.values());
    tryOnCartProducts = products.filter(product => product.product_url);
    updateTryOnCartLink();
    const availableCartUrls = new Set(
      tryOnCartProducts.map(product => product.product_url),
    );
    selectedTryOnCartUrls.forEach(productUrl => {
      if (!availableCartUrls.has(productUrl)) selectedTryOnCartUrls.delete(productUrl);
    });
    if (!tryOnCartChoicesInitialized) {
      tryOnCartProducts.forEach(product => {
        selectedTryOnCartUrls.add(product.product_url);
      });
      tryOnCartChoicesInitialized = true;
    }
    updateTryOnCartTotal();
    if (tryOnCartChoiceDialog?.open) renderTryOnCartChoices();
    const selectedProductUrls = new Set(
      selectedTryOnProductOptions().map(option => option.value),
    );
    const groups = new Map([
      ["upper_body", { label: "Prendas superiores", options: [], buttons: [] }],
      ["lower_body", { label: "Prendas inferiores", options: [], buttons: [] }],
      ["unsupported", {
        label: "No disponibles para prueba virtual",
        options: [],
        buttons: [],
      }],
    ]);
    products.forEach(product => {
      if (!product.product_url) return;
      const supportsTryOn = ["upper_body", "lower_body", "dresses"]
        .includes(product.category);
      const groupCategory = product.category === "dresses"
        ? "upper_body"
        : ["upper_body", "lower_body"].includes(product.category)
          ? product.category
          : "unsupported";
      const group = groups.get(
        groupCategory,
      );
      if (!group) return;
      const option = document.createElement("option");
      option.value = product.product_url;
      option.textContent = [
        product.store,
        product.brand,
        product.title,
        product.size ? `Talla ${product.size}` : "",
      ].filter(Boolean).join(" · ");
      option.disabled = !supportsTryOn;
      if (product.image_url) option.dataset.imageUrl = product.image_url;
      if (product.title) option.dataset.title = product.title;
      if (product.category) option.dataset.category = product.category;
      option.selected = selectedProductUrls.has(product.product_url);
      group.options.push(option);

      const row = document.createElement("div");
      row.className = "try-on-product-row";
      row.dataset.imageUrl = product.image_url || "";
      row.dataset.title = product.title || "";
      const button = document.createElement("button");
      button.type = "button";
      button.className = "try-on-product-option";
      button.dataset.vtonProductOption = "";
      button.dataset.productUrl = product.product_url;
      button.textContent = supportsTryOn
        ? option.textContent
        : `${option.textContent} · No disponible para prueba`;
      button.disabled = !supportsTryOn;
      if (!supportsTryOn) {
        button.title = "Esta categoría no es compatible con los proveedores del Probador.";
      }
      button.setAttribute(
        "aria-pressed",
        String(selectedProductUrls.has(product.product_url)),
      );
      if (product.image_url) button.dataset.imageUrl = product.image_url;
      if (product.title) button.dataset.title = product.title;
      if (product.category) button.dataset.category = product.category;
      button.setAttribute("aria-describedby", "vton-garment-tooltip");
      button.addEventListener("click", () => {
        const selectedOption = Array.from(tryOnProductSelect.options)
          .find(candidate => candidate.value === product.product_url);
        if (!selectedOption) {
          tryOnStatus.textContent = "No se pudo seleccionar esa prenda. Recarga el Probador.";
          console.error("La prenda no está disponible en el selector del Probador.");
          return;
        }
        if (selectedOption.selected) {
          selectedOption.selected = false;
        } else {
          const canCombine = ["upper_body", "lower_body"].includes(
            product.category,
          );
          selectedTryOnProductOptions().forEach(existingOption => {
            const existingCanCombine = [
              "upper_body",
              "lower_body",
            ].includes(existingOption.dataset.category);
            if (
              !canCombine
              || !existingCanCombine
              || existingOption.dataset.category === product.category
            ) {
              existingOption.selected = false;
            }
          });
          selectedOption.selected = true;
        }
        const selectedProductUrls = new Set(
          selectedTryOnProductOptions().map(option => option.value),
        );
        tryOnProductList.querySelectorAll("[data-vton-product-option]")
          .forEach(productButton => {
            productButton.setAttribute(
              "aria-pressed",
              String(selectedProductUrls.has(productButton.dataset.productUrl)),
            );
          });
        tryOnProductSelect.dispatchEvent(new Event("change", { bubbles: true }));
      });
      button.addEventListener("focus", () => {
        const bounds = button.getBoundingClientRect();
        showTryOnGarmentTooltip(row, bounds.right, bounds.top);
      });
      button.addEventListener("blur", hideTryOnGarmentTooltip);

      row.addEventListener("pointerenter", event => {
        showTryOnGarmentTooltip(row, event.clientX, event.clientY);
      });
      row.addEventListener("pointermove", event => {
        showTryOnGarmentTooltip(row, event.clientX, event.clientY);
      });
      row.addEventListener("pointerleave", hideTryOnGarmentTooltip);
      row.append(button);
      group.buttons.push(row);
    });
    const productCount = Array.from(groups.values()).reduce(
      (count, group) => count + group.options.length,
      0,
    );

    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.disabled = true;
    placeholder.textContent = productCount
      ? "Selecciona una prenda"
      : emptyMessage;
    const optionGroups = Array.from(groups.values())
      .filter(group => group.options.length)
      .map(group => {
        const optgroup = document.createElement("optgroup");
        optgroup.label = group.label;
        optgroup.append(...group.options);
        return optgroup;
      });
    groups.forEach((group, category) => {
      const optionsContainer = tryOnProductList.querySelector(
        `[data-vton-product-options="${category}"]`,
      );
      if (!optionsContainer) return;
      if (category === "unsupported") {
        optionsContainer.closest("[data-vton-product-group]").hidden =
          group.buttons.length === 0;
      }
      if (group.buttons.length) {
        optionsContainer.replaceChildren(...group.buttons);
        return;
      }
      if (category === "unsupported") {
        optionsContainer.replaceChildren();
        return;
      }
      const empty = document.createElement("p");
      empty.className = "try-on-product-empty";
      empty.textContent = productCount
        ? `Aún no hay ${category === "upper_body" ? "prendas superiores" : "prendas inferiores"}.`
        : emptyMessage;
      optionsContainer.replaceChildren(empty);
    });
    tryOnProductSelect.replaceChildren(placeholder, ...optionGroups);
    tryOnProductSelect.disabled = false;
    tryOnProductSelect.dispatchEvent(new Event("change"));
  };

  const loadInitialTryOnProducts = async () => {
    tryOnProductsController?.abort();
    const savedProducts = readSelectedCatalogGarments();
    const productsNeedingMetadata = savedProducts.filter(
      product => !product.category || !Number.isFinite(product.price_clp),
    );
    if (!productsNeedingMetadata.length) {
      renderTryOnProductOptions(
        savedProducts,
        "Selecciona una prenda desde Catálogo",
      );
      return;
    }

    tryOnProductsController = new AbortController();
    const params = new URLSearchParams();
    productsNeedingMetadata.slice(0, 24).forEach(product => {
      params.append("product_url", product.product_url);
    });
    try {
      const response = await fetch(`/api/vton-products?${params}`, {
        signal: tryOnProductsController.signal,
      });
      const data = await readJsonResponse(response, "Prendas seleccionadas");
      if (!response.ok) {
        throw new Error(data.error || `El servidor respondió HTTP ${response.status}.`);
      }
      renderTryOnProductOptions(
        data.products || [],
        "Selecciona una prenda desde Catálogo",
      );
    } catch (error) {
      if (error.name === "AbortError") return;
      renderTryOnProductOptions(
        [],
        "Selecciona una prenda desde Catálogo",
      );
      tryOnStatus.textContent = "No se pudieron cargar las prendas guardadas. Inténtalo nuevamente.";
      console.error("No se pudieron recuperar las prendas del catálogo.", error);
    }
  };

  tryOnSaveOutfitButton?.addEventListener("click", () => {
    if (!selectedTryOnProductOptions().length) {
      if (tryOnStatus) tryOnStatus.textContent = "Selecciona al menos una prenda para guardar un conjunto.";
      return;
    }
    if (tryOnSaveOutfitStatus) tryOnSaveOutfitStatus.textContent = "";
    if (tryOnSaveOutfitName) tryOnSaveOutfitName.value = "";
    if (tryOnSaveOutfitOccasion) tryOnSaveOutfitOccasion.value = "general";
    if (tryOnSaveOutfitWeather) tryOnSaveOutfitWeather.value = "general";
    updateSavedOutfitFolderOptions();
    tryOnSaveOutfitDialog?.showModal();
    tryOnSaveOutfitName?.focus();
  });
  tryOnSaveOutfitForm?.addEventListener("submit", event => {
    event.preventDefault();
    const name = tryOnSaveOutfitName?.value.trim() || "";
    if (!name) {
      if (tryOnSaveOutfitStatus) {
        tryOnSaveOutfitStatus.textContent = "Escribe un nombre para el conjunto.";
      }
      tryOnSaveOutfitName?.focus();
      return;
    }
    const selectedUrls = new Set(
      selectedTryOnProductOptions().map(option => option.value),
    );
    const selectedProducts = tryOnCartProducts
      .filter(product => selectedUrls.has(product.product_url))
      .map(normalizeSavedOutfitProduct)
      .filter(Boolean);
    if (!selectedProducts.length || selectedProducts.length !== selectedUrls.size) {
      reportSavedOutfitError(
        "No se pudieron identificar todas las prendas seleccionadas. Recarga el Probador e inténtalo nuevamente.",
        new Error("La selección del Probador no coincide con sus productos cargados."),
      );
      return;
    }
    const outfit = normalizeSavedOutfit({
      id: window.crypto?.randomUUID?.()
        || `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      name,
      saved_at: new Date().toISOString(),
      occasion: tryOnSaveOutfitOccasion?.value || "general",
      weather: tryOnSaveOutfitWeather?.value || "general",
      folder: tryOnSaveOutfitFolder?.value || "",
      products: selectedProducts,
    });
    if (!outfit) {
      reportSavedOutfitError(
        "No se pudo preparar el conjunto seleccionado.",
        new Error("El conjunto no contiene prendas válidas."),
      );
      return;
    }
    if (!persistSavedOutfits([outfit, ...savedOutfits])) return;
    renderSavedOutfits();
    tryOnSaveOutfitDialog?.close();
    tryOnSaveOutfitForm.reset();
    if (tryOnStatus) tryOnStatus.textContent = `Se guardó el conjunto «${outfit.name}».`;
  });
  tryOnClosetOutfitForm?.addEventListener("submit", event => {
    event.preventDefault();
    const name = tryOnClosetOutfitName?.value.trim() || "";
    if (!name) {
      if (tryOnClosetOutfitStatus) {
        tryOnClosetOutfitStatus.textContent = "Escribe un nombre para el conjunto.";
      }
      tryOnClosetOutfitName?.focus();
      return;
    }
    const selectedGarmentIds = selectedClosetOutfitGarmentIds();
    const selectedGarments = selectedGarmentIds
      .map(id => savedClosetGarments.find(garment => garment.id === id))
      .filter(Boolean);
    if (!selectedGarments.length || selectedGarments.length !== selectedGarmentIds.length) {
      if (tryOnClosetOutfitStatus) {
        tryOnClosetOutfitStatus.textContent =
          "Selecciona una o más prendas guardadas para el conjunto.";
      }
      return;
    }
    const outfit = normalizeSavedOutfit({
      id: window.crypto?.randomUUID?.()
        || `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      name,
      saved_at: new Date().toISOString(),
      occasion: tryOnClosetOutfitOccasion?.value || "general",
      weather: tryOnClosetOutfitWeather?.value || "general",
      folder: tryOnClosetOutfitFolder?.value || "",
      products: [],
      garments: selectedGarments.map(garment => ({
        id: garment.id,
        name: garment.name,
        category: garment.category,
      })),
    });
    if (!outfit) {
      reportSavedOutfitError(
        "No se pudo preparar el conjunto de Mis Prendas.",
        new Error("El conjunto necesita al menos una prenda guardada."),
      );
      return;
    }
    if (!persistSavedOutfits([outfit, ...savedOutfits])) return;
    tryOnClosetOutfitForm.reset();
    setClosetOutfitGarmentSelection([]);
    updateSavedOutfitFolderOptions();
    renderSavedOutfits();
    if (tryOnClosetOutfitStatus) {
      tryOnClosetOutfitStatus.textContent = `Se guardó el conjunto «${outfit.name}».`;
    }
  });
  tryOnPanel?.querySelector("[data-vton-save-outfit-close]")
    ?.addEventListener("click", () => tryOnSaveOutfitDialog?.close());
  tryOnPanel?.querySelector("[data-vton-save-outfit-cancel]")
    ?.addEventListener("click", () => tryOnSaveOutfitDialog?.close());
  tryOnSaveOutfitDialog?.addEventListener("click", event => {
    if (event.target === tryOnSaveOutfitDialog) tryOnSaveOutfitDialog.close();
  });
  tryOnClosetOutfitFolder?.addEventListener("change", () => {
    const selectedOption = tryOnClosetOutfitFolder.selectedOptions[0];
    if (selectedOption?.dataset.action === "create-folder") {
      tryOnClosetOutfitFolder.value = selectedClosetOutfitFolderValue;
      tryOnCreateFolderButton?.click();
      return;
    }
    selectedClosetOutfitFolderValue = tryOnClosetOutfitFolder.value;
  });
  tryOnCreateFolderButton?.addEventListener("click", () => {
    if (tryOnCreateFolderStatus) tryOnCreateFolderStatus.textContent = "";
    if (tryOnCreateFolderName) tryOnCreateFolderName.value = "";
    tryOnCreateFolderDialog?.showModal();
    tryOnCreateFolderName?.focus();
  });
  tryOnCreateFolderForm?.addEventListener("submit", event => {
    event.preventDefault();
    const folder = normalizeSavedOutfitFolderName(tryOnCreateFolderName?.value);
    if (!folder) {
      if (tryOnCreateFolderStatus) {
        tryOnCreateFolderStatus.textContent = "Escribe un nombre para la carpeta.";
      }
      tryOnCreateFolderName?.focus();
      return;
    }
    const duplicate = savedOutfitFolders.some(
      name => name.toLocaleLowerCase("es-CL") === folder.toLocaleLowerCase("es-CL"),
    );
    if (duplicate) {
      if (tryOnCreateFolderStatus) {
        tryOnCreateFolderStatus.textContent = "Ya existe una carpeta con ese nombre.";
      }
      tryOnCreateFolderName?.focus();
      return;
    }
    if (!persistSavedOutfitFolders([...savedOutfitFolders, folder])) return;
    updateSavedOutfitFolderOptions();
    if (tryOnSaveOutfitFolder) tryOnSaveOutfitFolder.value = folder;
    if (tryOnClosetOutfitFolder) {
      tryOnClosetOutfitFolder.value = folder;
      selectedClosetOutfitFolderValue = folder;
    }
    tryOnCreateFolderForm.reset();
    tryOnCreateFolderDialog?.close();
    renderSavedOutfits();
    if (tryOnSavedOutfitsStatus) {
      tryOnSavedOutfitsStatus.textContent = `Se creó la carpeta «${folder}».`;
    }
  });
  tryOnPanel?.querySelector("[data-vton-create-folder-close]")
    ?.addEventListener("click", () => tryOnCreateFolderDialog?.close());
  tryOnPanel?.querySelector("[data-vton-create-folder-cancel]")
    ?.addEventListener("click", () => tryOnCreateFolderDialog?.close());
  tryOnCreateFolderDialog?.addEventListener("click", event => {
    if (event.target === tryOnCreateFolderDialog) tryOnCreateFolderDialog.close();
  });
  tryOnOpenSavedOutfitsButtons.forEach(button => {
    button.addEventListener("click", () => {
      renderSavedOutfits();
      if (tryOnSavedOutfitsStatus) tryOnSavedOutfitsStatus.textContent = "";
      tryOnSavedOutfitsDialog?.showModal();
    });
  });
  tryOnSavedOutfitFolderFilter?.addEventListener("change", renderSavedOutfits);
  tryOnPanel?.querySelector("[data-vton-saved-outfits-close]")
    ?.addEventListener("click", () => tryOnSavedOutfitsDialog?.close());
  tryOnSavedOutfitsDialog?.addEventListener("click", event => {
    if (event.target === tryOnSavedOutfitsDialog) tryOnSavedOutfitsDialog.close();
  });
  updateTryOnSaveOutfitButton();

  window.addEventListener("calce:catalog-selection-updated", () => {
    void loadInitialTryOnProducts();
  });

  window.addEventListener("calce:catalog-selection-cleared", () => {
    selectedTryOnCartUrls.clear();
    tryOnCartChoicesInitialized = true;
    tryOnCartProducts = [];
    tryOnCartChoiceDialog?.close();
    tryOnPaymentChoiceDialog?.close();
    updateTryOnCartLink();
    updateTryOnCartTotal();
    void loadInitialTryOnProducts();
  });

  tryOnLink?.addEventListener("click", async event => {
    event.preventDefault();
    await tryOnPhotoSavePromise;
    window.location.assign(tryOnLink.href);
  });

  tryOnProductSelect?.addEventListener("change", () => {
    if (tryOnGenerateButton) {
      tryOnGenerateButton.disabled = (
        !selectedPhoto
        || tryOnPhotoDismissed
        || !tryOnPhotoSelectionMade
        || selectedTryOnProductOptions().length === 0
      );
    }
    updateTryOnSaveOutfitButton();
    tryOnResult.hidden = true;
  });

  const initializeTryOnPage = () => {
    if (!tryOnPagePanel || tryOnPagePanel.hidden || tryOnPageInitialized) return;
    tryOnPageInitialized = true;
    tryOnPhotoSelectionMade = false;
    selectedTuCalcePhoto = null;
    syncTryOnPhoto();
    void loadInitialTryOnProducts();
  };
  window.addEventListener("calce:protected-page-visible", event => {
    if (event.detail?.view === "try-on") initializeTryOnPage();
  });
  initializeTryOnPage();

  const fileAsBase64 = file => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = typeof reader.result === "string" ? reader.result : "";
      const separator = dataUrl.indexOf(",");
      if (separator < 0) {
        reject(new Error("No se pudo codificar la foto de Inicio."));
        return;
      }
      resolve(dataUrl.slice(separator + 1));
    };
    reader.onerror = () => reject(reader.error || new Error("No se pudo leer la foto de Inicio."));
    reader.readAsDataURL(file);
  });

  const optimizeTryOnPhoto = async file => {
    const bitmap = await createImageBitmap(file);
    try {
      const maxDimension = 1024;
      const scale = Math.min(
        1,
        maxDimension / Math.max(bitmap.width, bitmap.height),
      );
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      const context = canvas.getContext("2d");
      if (!context) {
        throw new Error("No se pudo preparar la foto para el Probador.");
      }
      context.fillStyle = "#fff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.imageSmoothingQuality = "high";
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      return await new Promise((resolve, reject) => {
        canvas.toBlob(
          blob => blob
            ? resolve(blob)
            : reject(new Error("No se pudo comprimir la foto para el Probador.")),
          "image/jpeg",
          0.82,
        );
      });
    } finally {
      bitmap.close();
    }
  };

  const closetGarmentsDatabaseName = "calce-my-garments";
  const closetGarmentsStoreName = "garments";
  const openClosetGarmentsDatabase = () => new Promise((resolve, reject) => {
    if (!window.indexedDB) {
      reject(new Error("Este navegador no permite guardar prendas."));
      return;
    }
    const request = window.indexedDB.open(closetGarmentsDatabaseName, 1);
    request.onupgradeneeded = () => {
      const database = request.result;
      if (!database.objectStoreNames.contains(closetGarmentsStoreName)) {
        database.createObjectStore(closetGarmentsStoreName, { keyPath: "id" });
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(
      request.error || new Error("No se pudo abrir el guardarropa."),
    );
    request.onblocked = () => reject(
      new Error("Cierra otras pestañas de Calce para actualizar el guardarropa."),
    );
  });
  const normalizeClosetGarment = garment => {
    if (
      !garment
      || typeof garment.id !== "string"
      || !garment.id
      || typeof garment.name !== "string"
      || !["upper_body", "lower_body", "dresses"].includes(garment.category)
      || !(garment.image instanceof Blob)
    ) return null;
    const name = garment.name.trim().slice(0, 60);
    if (!name) return null;
    return {
      id: garment.id,
      name,
      category: garment.category,
      image: garment.image,
      saved_at: typeof garment.saved_at === "string" ? garment.saved_at : "",
    };
  };
  const readClosetGarments = async () => {
    const database = await openClosetGarmentsDatabase();
    return new Promise((resolve, reject) => {
      const transaction = database.transaction(closetGarmentsStoreName, "readonly");
      const request = transaction.objectStore(closetGarmentsStoreName).getAll();
      request.onsuccess = () => {
        database.close();
        const records = Array.isArray(request.result) ? request.result : [];
        const garments = records.map(normalizeClosetGarment).filter(Boolean);
        if (garments.length !== records.length) {
          console.warn("Se omitieron prendas guardadas con datos incompletos.");
        }
        resolve(garments);
      };
      request.onerror = () => {
        database.close();
        reject(request.error || new Error("No se pudieron leer las prendas guardadas."));
      };
      transaction.onabort = () => {
        database.close();
        reject(transaction.error || new Error("No se pudieron leer las prendas guardadas."));
      };
    });
  };
  const writeClosetGarment = async garment => {
    const database = await openClosetGarmentsDatabase();
    return new Promise((resolve, reject) => {
      const transaction = database.transaction(closetGarmentsStoreName, "readwrite");
      transaction.objectStore(closetGarmentsStoreName).put(garment);
      transaction.oncomplete = () => {
        database.close();
        resolve();
      };
      transaction.onerror = () => {
        database.close();
        reject(transaction.error || new Error("No se pudo guardar la prenda."));
      };
      transaction.onabort = () => {
        database.close();
        reject(transaction.error || new Error("No se pudo guardar la prenda."));
      };
    });
  };
  const deleteClosetGarment = async id => {
    const database = await openClosetGarmentsDatabase();
    return new Promise((resolve, reject) => {
      const transaction = database.transaction(closetGarmentsStoreName, "readwrite");
      transaction.objectStore(closetGarmentsStoreName).delete(id);
      transaction.oncomplete = () => {
        database.close();
        resolve();
      };
      transaction.onerror = () => {
        database.close();
        reject(transaction.error || new Error("No se pudo eliminar la prenda."));
      };
      transaction.onabort = () => {
        database.close();
        reject(transaction.error || new Error("No se pudo eliminar la prenda."));
      };
    });
  };
  const useSavedClosetGarment = garment => {
    const file = new File(
      [garment.image],
      `${garment.name}.jpg`,
      { type: garment.image.type || "image/jpeg" },
    );
    if (tryOnCustomGarmentCategory) {
      tryOnCustomGarmentCategory.value = garment.category;
    }
    if (tryOnCustomResult) tryOnCustomResult.hidden = true;
    setCustomGarmentPreview(file, garment.id, garment.name);
    if (tryOnCustomStatus) {
      tryOnCustomStatus.textContent =
        `«${garment.name}» está lista para probarse con tu foto personal.`;
    }
  };
  const renderSavedClosetGarments = async () => {
    savedClosetGarments = await readClosetGarments();
    savedClosetGarmentImageUrls.forEach(url => URL.revokeObjectURL(url));
    savedClosetGarmentImageUrls.clear();
    const categories = [
      {
        value: "upper_body",
        empty: "Sin prendas superiores guardadas.",
      },
      {
        value: "lower_body",
        empty: "Sin prendas inferiores guardadas.",
      },
      {
        value: "dresses",
        empty: "Sin prendas completas guardadas.",
      },
    ];
    categories.forEach(category => {
      const list = tryOnSavedClosetGarmentLists.find(
        element => element.dataset.vtonSavedGarments === category.value,
      );
      if (!list) return;
      list.replaceChildren();
      const garments = savedClosetGarments.filter(
        garment => garment.category === category.value,
      );
      if (!garments.length) {
        const empty = document.createElement("p");
        empty.textContent = category.empty;
        list.append(empty);
        return;
      }
      garments.forEach(garment => {
        const card = document.createElement("article");
        card.className = "closet-garment-card";
        const imageUrl = URL.createObjectURL(garment.image);
        savedClosetGarmentImageUrls.set(garment.id, imageUrl);
        const name = document.createElement("h4");
        name.className = "closet-garment-name-tooltip-trigger";
        name.tabIndex = 0;
        const nameText = document.createElement("span");
        nameText.textContent = garment.name;
        const tooltipId = `closet-garment-image-tooltip-${garment.id}`;
        name.setAttribute("aria-describedby", tooltipId);
        const tooltip = document.createElement("span");
        tooltip.className = "closet-garment-image-tooltip";
        tooltip.id = tooltipId;
        tooltip.setAttribute("role", "tooltip");
        const image = document.createElement("img");
        image.src = imageUrl;
        image.alt = "";
        const tooltipName = document.createElement("span");
        tooltipName.textContent = garment.name;
        tooltip.append(image, tooltipName);
        name.append(nameText, tooltip);
        const useButton = document.createElement("button");
        useButton.className =
          "matices-button closet-garment-action closet-garment-try-on";
        useButton.type = "button";
        useButton.textContent = "↻";
        useButton.title = `Probar ${garment.name}`;
        useButton.setAttribute("aria-label", `Probar ${garment.name}`);
        useButton.addEventListener("click", () => useSavedClosetGarment(garment));
        const actions = document.createElement("div");
        actions.className = "closet-garment-card-actions";
        const deleteButton = document.createElement("button");
        deleteButton.className =
          "matices-button closet-garment-action closet-garment-delete";
        deleteButton.type = "button";
        deleteButton.textContent = "-";
        deleteButton.title = `Eliminar ${garment.name}`;
        deleteButton.setAttribute(
          "aria-label",
          `Eliminar ${garment.name} de Mis prendas guardadas`,
        );
        deleteButton.addEventListener("click", async () => {
          const dependentOutfits = savedOutfits.filter(outfit =>
            outfit.garments.some(item => item.id === garment.id),
          );
          if (
            dependentOutfits.length
            && !window.confirm(
              `«${garment.name}» forma parte de ${dependentOutfits.length} `
              + `${dependentOutfits.length === 1 ? "conjunto guardado" : "conjuntos guardados"}. `
              + "Al eliminarla, también se eliminarán esos conjuntos. ¿Continuar?",
            )
          ) return;

          deleteButton.disabled = true;
          const previousOutfits = savedOutfits;
          const nextOutfits = previousOutfits.filter(outfit =>
            !outfit.garments.some(item => item.id === garment.id),
          );
          const hasDependentOutfits = nextOutfits.length !== previousOutfits.length;
          if (hasDependentOutfits && !persistSavedOutfits(nextOutfits)) {
            deleteButton.disabled = false;
            return;
          }

          try {
            try {
              await deleteClosetGarment(garment.id);
            } catch (error) {
              if (
                hasDependentOutfits
                && !persistSavedOutfits(previousOutfits)
              ) {
                throw new Error(
                  `No se pudo eliminar la prenda: ${error.message} `
                  + "Tampoco se pudieron restaurar los conjuntos asociados.",
                );
              }
              throw error;
            }

            if (customGarmentSavedId === garment.id) {
              clearCustomGarmentPreview();
            }
            try {
              await renderSavedClosetGarments();
            } catch (error) {
              reportClosetGarmentError(
                "La prenda se eliminó, pero no se pudo actualizar la lista.",
                error,
              );
              return;
            }
            if (hasDependentOutfits) renderSavedOutfits();
            const message = `Se eliminó «${garment.name}» de Mis prendas guardadas.`
              + (hasDependentOutfits
                ? ` También se eliminaron ${dependentOutfits.length} `
                  + `${dependentOutfits.length === 1 ? "conjunto asociado" : "conjuntos asociados"}.`
                : "");
            if (tryOnCustomStatus) tryOnCustomStatus.textContent = message;
            if (hasDependentOutfits && tryOnSavedOutfitsStatus) {
              tryOnSavedOutfitsStatus.textContent = message;
            }
          } catch (error) {
            reportClosetGarmentError(
              "No se pudo eliminar la prenda. Inténtalo nuevamente.",
              error,
            );
          } finally {
            if (deleteButton.isConnected) deleteButton.disabled = false;
          }
        });
        actions.append(deleteButton, useButton);
        card.append(name, actions);
        list.append(card);
      });
    });
    const selectedGarmentIds = new Set(selectedClosetOutfitGarmentIds());
    tryOnClosetOutfitGarmentGroups.forEach(group => {
      const category = categories.find(
        item => item.value === group.dataset.vtonClosetOutfitOptions,
      );
      if (!category) return;
      group.replaceChildren();
      const garments = savedClosetGarments.filter(
        garment => garment.category === category.value,
      );
      if (!garments.length) {
        const empty = document.createElement("p");
        empty.textContent = category.empty;
        group.append(empty);
        return;
      }
      garments.forEach(garment => {
        const option = document.createElement("button");
        option.type = "button";
        option.className = "closet-outfit-garment-option";
        option.dataset.garmentId = garment.id;
        option.setAttribute(
          "aria-pressed",
          String(selectedGarmentIds.has(garment.id)),
        );
        option.setAttribute("aria-label", garment.name);
        const tooltipId = `closet-outfit-tooltip-${garment.id}`;
        option.setAttribute("aria-describedby", tooltipId);
        option.addEventListener("click", () => {
          option.setAttribute(
            "aria-pressed",
            String(option.getAttribute("aria-pressed") !== "true"),
          );
          updateClosetOutfitSaveButton();
        });
        const name = document.createElement("span");
        name.textContent = garment.name;
        const tooltip = document.createElement("span");
        tooltip.className = "closet-outfit-garment-tooltip";
        tooltip.id = tooltipId;
        tooltip.setAttribute("role", "tooltip");
        const image = document.createElement("img");
        image.src = savedClosetGarmentImageUrls.get(garment.id);
        image.alt = `Vista previa de ${garment.name}`;
        tooltip.append(image, document.createTextNode(garment.name));
        option.append(name, tooltip);
        group.append(option);
      });
    });
    updateSavedOutfitFolderOptions();
    updateClosetOutfitSaveButton();
  };
  const reportClosetGarmentError = (message, error) => {
    if (tryOnCustomStatus) tryOnCustomStatus.textContent = message;
    console.error(message, error);
  };
  const saveCurrentClosetGarment = async () => {
    if (!customGarmentFile) {
      if (tryOnCustomStatus) tryOnCustomStatus.textContent = "Elige una foto de prenda antes de guardarla.";
      return;
    }
    const name = tryOnCustomGarmentName?.value.trim().slice(0, 60) || "";
    if (!name) {
      if (tryOnCustomStatus) tryOnCustomStatus.textContent = "Escribe un nombre para la prenda.";
      tryOnCustomGarmentName?.focus();
      return;
    }
    const category = tryOnCustomGarmentCategory?.value || "upper_body";
    customGarmentSaveInProgress = true;
    updateCustomTryOnButton();
    if (tryOnCustomGarmentRemove) tryOnCustomGarmentRemove.disabled = true;
    try {
      const image = await optimizeTryOnPhoto(customGarmentFile);
      const garment = normalizeClosetGarment({
        id: window.crypto?.randomUUID?.()
          || `${Date.now()}-${Math.random().toString(36).slice(2)}`,
        name,
        category,
        image,
        saved_at: new Date().toISOString(),
      });
      if (!garment) {
        throw new Error("La prenda necesita nombre, categoría e imagen válidos.");
      }
      await writeClosetGarment(garment);
      clearCustomGarmentPreview();
      try {
        await renderSavedClosetGarments();
      } catch (error) {
        reportClosetGarmentError(
          "La prenda se guardó, pero no se pudo actualizar la lista.",
          error,
        );
        return;
      }
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent =
          `«${garment.name}» se guardó en Mis Prendas. Ya puedes cargar otra imagen.`;
      }
    } catch (error) {
      reportClosetGarmentError(
        "No se pudo guardar la prenda. Revisa el almacenamiento disponible e inténtalo nuevamente.",
        error,
      );
    } finally {
      customGarmentSaveInProgress = false;
      if (tryOnCustomGarmentRemove) tryOnCustomGarmentRemove.disabled = false;
      updateCustomTryOnButton();
    }
  };
  const setCustomGarmentPreview = (file, savedId = null, name = "") => {
    if (customGarmentPreviewUrl) URL.revokeObjectURL(customGarmentPreviewUrl);
    customGarmentFile = file;
    customGarmentSavedId = savedId;
    customGarmentPreviewUrl = URL.createObjectURL(file);
    if (tryOnCustomGarmentPreview) {
      tryOnCustomGarmentPreview.src = customGarmentPreviewUrl;
      tryOnCustomGarmentPreview.hidden = false;
    }
    if (tryOnCustomGarmentName) {
      tryOnCustomGarmentName.value = name
        || file.name.replace(/\.[^.]+$/, "").slice(0, 60);
    }
    if (tryOnCustomGarmentEmpty) tryOnCustomGarmentEmpty.hidden = true;
    if (tryOnCustomGarmentActions) tryOnCustomGarmentActions.hidden = true;
    if (tryOnCustomGarmentRemove) tryOnCustomGarmentRemove.hidden = false;
    if (tryOnCustomResult) tryOnCustomResult.hidden = true;
    updateCustomTryOnButton();
  };
  const clearCustomGarmentPreview = () => {
    if (customGarmentPreviewUrl) URL.revokeObjectURL(customGarmentPreviewUrl);
    customGarmentPreviewUrl = null;
    customGarmentFile = null;
    customGarmentSavedId = null;
    if (tryOnCustomGarmentPreview) {
      tryOnCustomGarmentPreview.removeAttribute("src");
      tryOnCustomGarmentPreview.hidden = true;
    }
    if (tryOnCustomGarmentName) {
      tryOnCustomGarmentName.value = "";
      tryOnCustomGarmentName.disabled = false;
    }
    if (tryOnCustomGarmentEmpty) tryOnCustomGarmentEmpty.hidden = false;
    if (tryOnCustomGarmentActions) tryOnCustomGarmentActions.hidden = false;
    if (tryOnCustomGarmentRemove) tryOnCustomGarmentRemove.hidden = true;
    if (tryOnCustomResult) tryOnCustomResult.hidden = true;
    if (tryOnCustomGarmentCamera) tryOnCustomGarmentCamera.value = "";
    if (tryOnCustomGarmentGallery) tryOnCustomGarmentGallery.value = "";
    updateCustomTryOnButton();
  };
  const handleCustomGarmentFile = file => {
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent =
          "Selecciona un archivo de imagen para tu prenda.";
      }
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent = "La foto de la prenda debe tener un tamaño máximo de 10 MB.";
      }
      return;
    }
    setCustomGarmentPreview(file);
    if (tryOnCustomGarmentCategory) tryOnCustomGarmentCategory.disabled = false;
    if (tryOnCustomStatus) {
      tryOnCustomStatus.textContent =
        "Prenda lista. Puedes probarla o guardarla en Mis Prendas.";
    }
  };
  const handleCustomGarmentSelection = event => {
    const file = event.target.files?.[0];
    event.target.value = "";
    handleCustomGarmentFile(file);
  };
  const setClosetPersonPhoto = file => {
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent = "Selecciona un archivo de imagen para Tu Foto.";
      }
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent =
          "La foto personal debe tener un tamaño máximo de 10 MB.";
      }
      return;
    }
    closetPersonPhotoOverrideActive = true;
    closetPersonPhotoOverride = file;
    if (tryOnCustomResult) tryOnCustomResult.hidden = true;
    if (tryOnCustomResultImage) tryOnCustomResultImage.removeAttribute("src");
    syncTryOnPhoto();
    if (tryOnCustomStatus) {
      tryOnCustomStatus.textContent = "Foto lista para probar tus prendas.";
    }
  };
  const handleClosetPersonPhotoSelection = event => {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = "";
    if (tryOnClosetPersonCamera) tryOnClosetPersonCamera.value = "";
    if (tryOnClosetPersonGallery) tryOnClosetPersonGallery.value = "";
    setClosetPersonPhoto(file);
  };
  const handleClosetPersonDragOver = event => {
    if (!Array.from(event.dataTransfer?.types || []).includes("Files")) return;
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
    tryOnClosetPersonDropZone?.classList.add("is-drag-over");
  };
  tryOnClosetPersonDropZone?.addEventListener(
    "dragenter",
    handleClosetPersonDragOver,
  );
  tryOnClosetPersonDropZone?.addEventListener(
    "dragover",
    handleClosetPersonDragOver,
  );
  tryOnClosetPersonDropZone?.addEventListener("dragleave", event => {
    if (
      event.relatedTarget instanceof Node
      && tryOnClosetPersonDropZone.contains(event.relatedTarget)
    ) return;
    tryOnClosetPersonDropZone.classList.remove("is-drag-over");
  });
  tryOnClosetPersonDropZone?.addEventListener("drop", event => {
    if (!event.dataTransfer?.files.length) return;
    event.preventDefault();
    tryOnClosetPersonDropZone.classList.remove("is-drag-over");
    const files = Array.from(event.dataTransfer.files);
    if (files.length > 1) {
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent = "Suelta una sola foto personal a la vez.";
      }
      return;
    }
    setClosetPersonPhoto(files[0]);
  });
  tryOnClosetPersonCamera?.addEventListener(
    "change",
    handleClosetPersonPhotoSelection,
  );
  tryOnClosetPersonGallery?.addEventListener(
    "change",
    handleClosetPersonPhotoSelection,
  );
  tryOnClosetPersonRemoveButton?.addEventListener("click", () => {
    closetPersonPhotoOverrideActive = true;
    closetPersonPhotoOverride = null;
    if (tryOnCustomResult) tryOnCustomResult.hidden = true;
    if (tryOnCustomResultImage) tryOnCustomResultImage.removeAttribute("src");
    if (tryOnCustomStatus) {
      tryOnCustomStatus.textContent =
        "Toma una foto, elige una de tu galería o arrástrala a Tu Foto.";
    }
    syncTryOnPhoto();
  });
  const handleCustomGarmentDragOver = event => {
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
    tryOnCustomGarmentDropZone?.classList.add("is-drag-over");
  };
  tryOnCustomGarmentDropZone?.addEventListener(
    "dragenter",
    handleCustomGarmentDragOver,
  );
  tryOnCustomGarmentDropZone?.addEventListener(
    "dragover",
    handleCustomGarmentDragOver,
  );
  tryOnCustomGarmentDropZone?.addEventListener("dragleave", event => {
    if (
      event.relatedTarget instanceof Node
      && tryOnCustomGarmentDropZone.contains(event.relatedTarget)
    ) return;
    tryOnCustomGarmentDropZone.classList.remove("is-drag-over");
  });
  tryOnCustomGarmentDropZone?.addEventListener("drop", event => {
    event.preventDefault();
    tryOnCustomGarmentDropZone.classList.remove("is-drag-over");
    const files = Array.from(event.dataTransfer?.files || []);
    if (!files.length) return;
    if (files.length > 1) {
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent = "Suelta una sola imagen de prenda a la vez.";
      }
      return;
    }
    handleCustomGarmentFile(files[0]);
  });
  tryOnCustomGarmentCamera?.addEventListener("change", handleCustomGarmentSelection);
  tryOnCustomGarmentGallery?.addEventListener("change", handleCustomGarmentSelection);
  tryOnCustomGarmentRemove?.addEventListener("click", clearCustomGarmentPreview);
  tryOnCustomGarmentSaveButton?.addEventListener(
    "click",
    () => void saveCurrentClosetGarment(),
  );
  tryOnCustomGarmentCategory?.addEventListener("change", () => {
    if (customGarmentSavedId) {
      customGarmentSavedId = null;
      updateCustomTryOnButton();
    }
    if (tryOnCustomResult) tryOnCustomResult.hidden = true;
  });
  void renderSavedClosetGarments().catch(error => {
    reportClosetGarmentError(
      "No se pudieron cargar las prendas guardadas en este navegador.",
      error,
    );
  });
  tryOnCustomGenerateButton?.addEventListener("click", async () => {
    const closetPersonPhoto = getClosetPersonPhoto();
    if (!hasClosetPersonPhoto()) {
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent =
          "Primero selecciona tu foto personal en Tu Calce.";
      }
      return;
    }
    if (!customGarmentFile) {
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent = "Toma o elige una foto de la prenda.";
      }
      return;
    }
    if (customGarmentFile.size > 10 * 1024 * 1024) {
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent = "La foto de la prenda debe tener un tamaño máximo de 10 MB.";
      }
      return;
    }
    if (closetPersonPhoto.size > 10 * 1024 * 1024) {
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent = "La foto de Tu Calce debe tener un tamaño máximo de 10 MB.";
      }
      return;
    }

    tryOnRequestController?.abort();
    tryOnRequestController = new AbortController();
    const timeout = window.setTimeout(() => tryOnRequestController.abort(), 600000);
    tryOnCustomGenerateButton.disabled = true;
    if (tryOnCustomResult) tryOnCustomResult.hidden = true;
    if (tryOnCustomStatus) tryOnCustomStatus.textContent = "Preparando tus fotos y la sesión…";
    try {
      const [accessToken, optimizedPerson, optimizedGarment] = await Promise.all([
        window.calceGetAccessToken?.(),
        optimizeTryOnPhoto(closetPersonPhoto),
        optimizeTryOnPhoto(customGarmentFile),
      ]);
      if (!accessToken) {
        if (tryOnCustomStatus) tryOnCustomStatus.textContent = "Inicia sesión para usar el Probador.";
        return;
      }
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent = "Generando la prueba de tu prenda…";
      }
      const provider = tryOnClosetProviderSelect?.value || "automatic";
      const response = await fetch("/api/try-on", {
        method: "POST",
        headers: {
          "Authorization": `Bearer ${accessToken}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          person_image_base64: await fileAsBase64(optimizedPerson),
          garment_image_base64: await fileAsBase64(optimizedGarment),
          garment_category: tryOnCustomGarmentCategory?.value || "upper_body",
          provider,
          gender: tryOnClosetGenderSelect?.value || "woman",
        }),
        signal: tryOnRequestController.signal,
      });
      const data = await readJsonResponse(response, "Mis Prendas");
      if (!response.ok) {
        throw new Error(data.error || `El servidor respondió HTTP ${response.status}.`);
      }
      let resultImageSource;
      if (typeof data.result_image_url === "string") {
        const resultUrl = new URL(data.result_image_url);
        if (resultUrl.protocol !== "https:") {
          throw new Error("El proveedor devolvió una URL de imagen no segura.");
        }
        resultImageSource = resultUrl.href;
      } else if (
        typeof data.result_image_data_url === "string"
        && /^data:image\/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}$/
          .test(data.result_image_data_url)
      ) {
        resultImageSource = data.result_image_data_url;
      } else {
        throw new Error("El proveedor no devolvió una imagen válida.");
      }
      if (tryOnCustomResultImage) tryOnCustomResultImage.src = resultImageSource;
      if (tryOnCustomResultStatus) {
        tryOnCustomResultStatus.textContent = data.detail || "Prueba virtual completada.";
      }
      if (tryOnCustomResult) tryOnCustomResult.hidden = false;
      if (tryOnCustomStatus) tryOnCustomStatus.textContent = "Prueba virtual completada.";
    } catch (error) {
      if (tryOnCustomStatus) {
        tryOnCustomStatus.textContent = error.name === "AbortError"
          ? "La solicitud tardó demasiado y se canceló. Inténtalo nuevamente."
          : error.message || "No se pudo completar la prueba virtual.";
      }
      console.error("No se pudo probar la prenda propia.", error);
    } finally {
      window.clearTimeout(timeout);
      updateCustomTryOnButton();
    }
  });

  tryOnGenerateButton?.addEventListener("click", async () => {
    const productUrls = selectedTryOnProductOptions().map(option => option.value);
    const provider = tryOnProviderSelect?.value || "automatic";
    if (!tryOnProductSelect) {
      tryOnStatus.textContent = "No se pudo cargar el selector de prendas. Recarga la página.";
      console.error("No se encontró el selector de prendas del Probador.");
      return;
    }
    if (
      !selectedPhoto
      || tryOnPhotoDismissed
      || !tryOnPhotoSelectionMade
      || !productUrls.length
    ) {
      tryOnStatus.textContent = "Selecciona una foto y al menos una prenda.";
      return;
    }
    if (selectedPhoto.size > 10 * 1024 * 1024) {
      tryOnStatus.textContent = "La foto debe tener un tamaño máximo de 10 MB.";
      return;
    }

    tryOnRequestController?.abort();
    tryOnRequestController = new AbortController();
    const timeout = window.setTimeout(() => tryOnRequestController.abort(), 600000);
    tryOnGenerateButton.disabled = true;
    tryOnResult.hidden = true;
    tryOnStatus.textContent = "Preparando la foto y la sesión…";
    try {
      const [accessToken, optimizedPhoto] = await Promise.all([
        window.calceGetAccessToken?.(),
        optimizeTryOnPhoto(selectedPhoto),
      ]);
      if (!accessToken) {
        tryOnStatus.textContent = "Inicia sesión para usar el Probador.";
        return;
      }
      const personImageBase64 = await fileAsBase64(optimizedPhoto);
      const providerStatus = {
        automatic: "Probando los proveedores disponibles en orden…",
        rapidapi: "Generando con Try on Clothes Pro…",
        datatobiz: "Generando directamente con DataToBiz…",
        diffusion: "Generando directamente con Try-On Diffusion…",
        refiner: "Generando y refinando con dos APIs…",
        vton4: "Generando directamente con Virtual Try On 4…",
        clothing_tryon: "Generando directamente con Clothing Try-On API…",
      };
      tryOnStatus.textContent = providerStatus[provider] || providerStatus.automatic;
      const response = await fetch("/api/try-on", {
        method: "POST",
        headers: {
          "Authorization": `Bearer ${accessToken}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          person_image_base64: personImageBase64,
          product_urls: productUrls,
          provider,
          gender: tryOnGenderSelect?.value || "woman",
        }),
        signal: tryOnRequestController.signal,
      });
      const data = await readJsonResponse(response, "Probador");
      if (!response.ok) {
        throw new Error(data.error || `El servidor respondió HTTP ${response.status}.`);
      }
      let resultImageSource;
      if (typeof data.result_image_url === "string") {
        const resultUrl = new URL(data.result_image_url);
        if (resultUrl.protocol !== "https:") {
          throw new Error("El proveedor devolvió una URL de imagen no segura.");
        }
        resultImageSource = resultUrl.href;
      } else if (
        typeof data.result_image_data_url === "string"
        && /^data:image\/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}$/
          .test(data.result_image_data_url)
      ) {
        resultImageSource = data.result_image_data_url;
      } else {
        throw new Error("El proveedor no devolvió una imagen válida.");
      }
      tryOnResultImage.src = resultImageSource;
      tryOnResultStatus.textContent = data.detail || "Prueba virtual completada.";
      tryOnResult.hidden = false;
      tryOnStatus.textContent = data.status === "simulation"
        ? "Modo simulación: todavía no se ha integrado la inferencia del modelo VTON."
        : "Prueba virtual completada.";
    } catch (error) {
      tryOnStatus.textContent = error.name === "AbortError"
        ? "La solicitud tardó demasiado y se canceló. Inténtalo nuevamente."
        : error.message || "No se pudo completar la prueba virtual.";
      console.error(
        "No se pudo completar la prueba virtual con los proveedores disponibles.",
        error,
      );
    } finally {
      window.clearTimeout(timeout);
      if (tryOnGenerateButton) {
        tryOnGenerateButton.disabled = (
          !selectedPhoto
          || tryOnPhotoDismissed
          || !tryOnPhotoSelectionMade
          || selectedTryOnProductOptions().length === 0
        );
      }
    }
  });

  const openPhotoDatabase = () => new Promise((resolve, reject) => {
    const request = indexedDB.open(rememberedPhotoDatabase, 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore(rememberedPhotoStore);
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error || new Error("No se pudo abrir el almacenamiento local de fotos."));
    request.onblocked = () => reject(new Error("El almacenamiento local de fotos está bloqueado por otra pestaña."));
  });

  const saveRememberedPhoto = async file => {
    const database = await openPhotoDatabase();
    try {
      await new Promise((resolve, reject) => {
        const transaction = database.transaction(rememberedPhotoStore, "readwrite");
        transaction.objectStore(rememberedPhotoStore).put({
          blob: file,
          name: file.name,
          type: file.type,
          lastModified: file.lastModified,
        }, "selected-photo");
        transaction.oncomplete = resolve;
        transaction.onerror = () => reject(transaction.error || new Error("No se pudo guardar la foto."));
        transaction.onabort = () => reject(transaction.error || new Error("Se canceló el guardado de la foto."));
      });
    } finally {
      database.close();
    }
  };

  const loadRememberedPhoto = async () => {
    const database = await openPhotoDatabase();
    try {
      return await new Promise((resolve, reject) => {
        const transaction = database.transaction(rememberedPhotoStore, "readonly");
        const request = transaction.objectStore(rememberedPhotoStore).get("selected-photo");
        request.onsuccess = () => resolve(request.result || null);
        request.onerror = () => reject(request.error || new Error("No se pudo recuperar la foto guardada."));
      });
    } finally {
      database.close();
    }
  };

  const deleteRememberedPhoto = async () => {
    const database = await openPhotoDatabase();
    try {
      await new Promise((resolve, reject) => {
        const transaction = database.transaction(rememberedPhotoStore, "readwrite");
        transaction.objectStore(rememberedPhotoStore).delete("selected-photo");
        transaction.oncomplete = resolve;
        transaction.onerror = () => reject(transaction.error || new Error("No se pudo borrar la foto guardada."));
        transaction.onabort = () => reject(transaction.error || new Error("Se canceló el borrado de la foto."));
      });
    } finally {
      database.close();
    }
  };

  const getTryOnPhotoKey = (
    sessionKey = tryOnPhotoSessionKey,
    prefix = "try-on-session",
  ) => {
    let key = sessionStorage.getItem(sessionKey);
    if (!key) {
      key = `${prefix}-${crypto.randomUUID()}`;
      sessionStorage.setItem(sessionKey, key);
    }
    return key;
  };

  const saveTryOnPhotoForSession = async (
    file,
    sessionKey = tryOnPhotoSessionKey,
    prefix = "try-on-session",
  ) => {
    const key = getTryOnPhotoKey(sessionKey, prefix);
    const database = await openPhotoDatabase();
    try {
      await new Promise((resolve, reject) => {
        const transaction = database.transaction(rememberedPhotoStore, "readwrite");
        transaction.objectStore(rememberedPhotoStore).put({
          blob: file,
          name: file.name,
          type: file.type,
          lastModified: file.lastModified,
          expiresAt: Date.now() + tryOnPhotoLifetime,
        }, key);
        transaction.oncomplete = resolve;
        transaction.onerror = () => reject(
          transaction.error || new Error("No se pudo conservar la foto para el Probador.")
        );
        transaction.onabort = () => reject(
          transaction.error || new Error("Se canceló la preparación de la foto para el Probador.")
        );
      });
    } finally {
      database.close();
    }
  };

  const loadTryOnPhotoForSession = async (
    sessionKey = tryOnPhotoSessionKey,
  ) => {
    const key = sessionStorage.getItem(sessionKey);
    if (!key) return null;
    const database = await openPhotoDatabase();
    try {
      return await new Promise((resolve, reject) => {
        const transaction = database.transaction(rememberedPhotoStore, "readonly");
        const request = transaction.objectStore(rememberedPhotoStore).get(key);
        request.onsuccess = () => resolve(request.result || null);
        request.onerror = () => reject(
          request.error || new Error("No se pudo recuperar la foto para el Probador.")
        );
      });
    } finally {
      database.close();
    }
  };

  const removeTryOnPhotoForSession = async (
    sessionKey = tryOnPhotoSessionKey,
  ) => {
    const key = sessionStorage.getItem(sessionKey);
    sessionStorage.removeItem(sessionKey);
    if (!key) return;
    const database = await openPhotoDatabase();
    try {
      await new Promise((resolve, reject) => {
        const transaction = database.transaction(rememberedPhotoStore, "readwrite");
        transaction.objectStore(rememberedPhotoStore).delete(key);
        transaction.oncomplete = resolve;
        transaction.onerror = () => reject(
          transaction.error || new Error("No se pudo eliminar la foto temporal.")
        );
      });
    } finally {
      database.close();
    }
  };

  const cleanExpiredTryOnPhotos = async () => {
    const database = await openPhotoDatabase();
    try {
      await new Promise((resolve, reject) => {
        const transaction = database.transaction(rememberedPhotoStore, "readwrite");
        const cursorRequest = transaction.objectStore(rememberedPhotoStore).openCursor();
        cursorRequest.onsuccess = () => {
          const cursor = cursorRequest.result;
          if (!cursor) return;
          const value = cursor.value;
          if (
            typeof cursor.key === "string"
            && cursor.key.startsWith("try-on-session-")
            && Number(value?.expiresAt) <= Date.now()
          ) {
            cursor.delete();
          }
          cursor.continue();
        };
        transaction.oncomplete = resolve;
        transaction.onerror = () => reject(
          transaction.error || new Error("No se pudieron limpiar fotos temporales.")
        );
      });
    } finally {
      database.close();
    }
  };

  const persistSelectedPhoto = async (file, notifyAccount = true) => {
    if (!rememberBox?.checked) return;
    if (notifyAccount) {
      window.dispatchEvent(new CustomEvent("matices:photo-selected", {
        detail: { file },
      }));
    }
    try {
      localStorage.setItem(rememberedPhotoEnabledKey, "true");
      await saveRememberedPhoto(file);
      rememberStatus.textContent = file.size > maxRememberedPhotoSize
        ? "Foto guardada en este navegador; supera el límite de 10 MB para la cuenta."
        : "Foto guardada en este navegador.";
    } catch (error) {
      rememberStatus.textContent = "No se pudo guardar la foto en este navegador.";
      console.error("No se pudo guardar la foto recordada.", error);
    }
  };

  const stopCamera = () => {
    cameraStream?.getTracks().forEach(track => track.stop());
    cameraStream = null;
    if (cameraVideo) cameraVideo.srcObject = null;
    if (cameraPanel) cameraPanel.hidden = true;
    if (cameraButton) cameraButton.disabled = false;
  };

  const stopTryOnCamera = () => {
    tryOnCameraStream?.getTracks().forEach(track => track.stop());
    tryOnCameraStream = null;
    if (tryOnCameraVideo) tryOnCameraVideo.srcObject = null;
    if (tryOnCameraPanel) tryOnCameraPanel.hidden = true;
    if (tryOnCameraOpenButton) tryOnCameraOpenButton.disabled = false;
  };

  const showSelectedPhoto = (
    file,
    persist = true,
    resetAnalysis = true,
    isTuCalcePhoto = true,
  ) => {
    selectedPhoto = file;
    if (isTuCalcePhoto) selectedTuCalcePhoto = file;
    if (isTuCalcePhoto && resetAnalysis) changedWizardSteps.add(1);
    tryOnPhotoDismissed = false;
    const photoSaves = [saveTryOnPhotoForSession(file)];
    if (isTuCalcePhoto) {
      photoSaves.push(saveTryOnPhotoForSession(
        file,
        tuCalcePhotoSessionKey,
        "try-on-session-tu-calce",
      ));
    }
    tryOnPhotoSavePromise = Promise.all(photoSaves)
      .then(() => true)
      .catch(error => {
        console.error("No se pudo conservar la foto para el Probador.", error);
        if (rememberStatus) {
          rememberStatus.textContent = "La foto no se pudo preparar para el Probador en esta sesión.";
        }
        return false;
      });
    syncTryOnPhoto();
    nextButton.disabled = true;
    if (resetAnalysis) {
      resetCalcePhotoSaveForm();
      currentPalette = [];
      window.dispatchEvent(new CustomEvent("matices:palette-updated"));
      paletteSummaryStatus.textContent = "Completa el análisis de la foto para ver tu paleta.";
      paletteSummaryColors.replaceChildren();
      try {
        sessionStorage.removeItem(paletteStorageKey);
      } catch (error) {
        console.error("No se pudo limpiar la paleta anterior de la sesión.", error);
      }
    }

    const reader = new FileReader();
    reader.onload = () => {
      preview.src = reader.result;
      previewBox.hidden = false;
      if (photoActions) photoActions.hidden = true;
      if (rememberRow) rememberRow.hidden = false;
      nextButton.disabled = false;
      setStatus("");
      if (persist) persistSelectedPhoto(file);
    };
    reader.onerror = () => {
      selectedPhoto = null;
      previewBox.hidden = true;
      if (photoActions) photoActions.hidden = false;
      if (rememberRow) rememberRow.hidden = true;
      syncTryOnPhoto();
      setStatus("No se pudo mostrar la foto. Intenta seleccionarla nuevamente.");
    };
    reader.readAsDataURL(file);
  };

  const restoreRememberedPhoto = async () => {
    try {
      await window.calceAuthStateReady;
      if (window.calceAuthenticated) return;
      rememberBox.checked = false;
      localStorage.removeItem(rememberedPhotoEnabledKey);
      await deleteRememberedPhoto();
    } catch (error) {
      rememberStatus.textContent = "No se pudo limpiar una foto local sin sesión.";
      console.error("No se pudo limpiar una foto local de sesión anónima.", error);
    }
  };

  const removeSelectedPhoto = () => {
    changedWizardSteps.add(1);
    window.dispatchEvent(new CustomEvent("matices:photo-removed"));
    resetCalcePhotoSaveForm();
    selectedPhoto = null;
    selectedTuCalcePhoto = null;
    tryOnPhotoDismissed = false;
    syncTryOnPhoto();
    Promise.all([
      removeTryOnPhotoForSession(),
      removeTryOnPhotoForSession(tuCalcePhotoSessionKey),
    ]).catch(error => {
      console.error("No se pudieron eliminar las fotos de la sesión.", error);
    });
    if (fileInput) fileInput.value = "";
    if (preview) preview.removeAttribute("src");
    if (previewBox) previewBox.hidden = true;
    if (photoActions) photoActions.hidden = false;
    if (rememberRow) rememberRow.hidden = true;
    if (rememberBox) rememberBox.checked = false;
    if (rememberStatus) rememberStatus.textContent = "Eliminando la foto guardada…";
    if (nextButton) nextButton.disabled = true;
    currentPalette = [];
    window.dispatchEvent(new CustomEvent("matices:palette-updated"));
    paletteSummaryStatus.textContent = "Completa el análisis de la foto para ver tu paleta.";
    paletteSummaryColors.replaceChildren();
    try {
      sessionStorage.removeItem(paletteStorageKey);
    } catch (error) {
      console.error("No se pudo eliminar la paleta asociada a la foto.", error);
    }
    try {
      localStorage.removeItem(rememberedPhotoEnabledKey);
      deleteRememberedPhoto().then(() => {
        if (rememberStatus) rememberStatus.textContent = "Foto eliminada del navegador.";
      }).catch(error => {
        if (rememberStatus) rememberStatus.textContent = "No se pudo borrar la foto guardada.";
        console.error("No se pudo borrar la foto recordada.", error);
      });
    } catch (error) {
      if (rememberStatus) rememberStatus.textContent = "No se pudo borrar la foto guardada.";
      console.error("No se pudo borrar la preferencia de foto.", error);
    }
    setStatus("Imagen eliminada. Puedes elegir o tomar otra foto.");
  };

  const dismissTryOnPhoto = () => {
    tryOnPhotoDismissed = true;
    if (tryOnResult) tryOnResult.hidden = true;
    if (tryOnResultImage) tryOnResultImage.removeAttribute("src");
    if (tryOnResultStatus) tryOnResultStatus.textContent = "";
    if (tryOnStatus) tryOnStatus.textContent = "";
    syncTryOnPhoto();
  };

  window.addEventListener("matices:clear-account-data", () => {
    closetPersonPhotoOverride = null;
    closetPersonPhotoOverrideActive = false;
    removeSelectedPhoto();
  });

  const updateProgress = step => {
    const steps = Math.max(1, wizardSteps.length);
    const progress = (step / steps) * 100;
    if (progressFill) progressFill.style.width = `${progress}%`;
    if (progressBar) progressBar.setAttribute("aria-valuenow", String(step));
    wizardSteps.forEach((step, index) => {
      step.classList.toggle("is-active", index < currentStep);
    });
  };

  const showStep = step => {
    currentStep = Math.max(1, Math.min(step, panels.length));
    wizard.classList.remove("is-account-view");
    wizard.closest("#home-panel")?.classList.remove("is-account-view");
    if (accountPanel) accountPanel.hidden = true;
    window.dispatchEvent(new CustomEvent("calce:close-account"));
    if (currentStep !== 1) stopCamera();
    panels.forEach(panel => {
      panel.hidden = Number(panel.dataset.wizardPanel) !== currentStep;
    });
    if (stepInput) stepInput.value = String(currentStep);
    updateProgress(currentStep);
    accountLinks.forEach(link => link.removeAttribute("aria-current"));
    document.getElementById("home-link")?.setAttribute("aria-current", "page");
    wizard.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const showAccount = () => {
    if (!accountPanel) return;
    stopCamera();
    wizard.classList.add("is-account-view");
    wizard.closest("#home-panel")?.classList.add("is-account-view");
    panels.forEach(panel => {
      panel.hidden = true;
    });
    accountPanel.hidden = false;
    document.getElementById("home-link")?.removeAttribute("aria-current");
    document.getElementById("catalog-link")?.removeAttribute("aria-current");
    const selectedAuthMode = accountLinks.find(
      link => link.getAttribute("aria-current") === "page",
    )?.dataset.openAccount
      || (new URLSearchParams(window.location.search).get("auth_mode") === "sign-up"
        ? "sign-up"
        : "sign-in");
    accountLinks.forEach(link => {
      if (link.dataset.openAccount === selectedAuthMode) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    });
    wizard.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  window.addEventListener("calce:open-account", () => {
    showAccount();
  });

  const rgbToHex = (r, g, b) => [r, g, b].map(value => value.toString(16).padStart(2, "0")).join("").toUpperCase();

  const rgbToHsl = (r, g, b) => {
    const red = r / 255;
    const green = g / 255;
    const blue = b / 255;
    const max = Math.max(red, green, blue);
    const min = Math.min(red, green, blue);
    const delta = max - min;
    const l = (max + min) / 2;

    let h = 0;
    let s = 0;
    if (delta !== 0) {
      s = delta / (1 - Math.abs(2 * l - 1));
      switch (max) {
        case red: h = ((green - blue) / delta) % 6; break;
        case green: h = (blue - red) / delta + 2; break;
        default: h = (red - green) / delta + 4; break;
      }
      h *= 60;
      if (h < 0) h += 360;
    }

    return { h, s, l };
  };

  const colorNameFromHex = hex => {
    const rgb = hex.replace("#", "");
    const [r, g, b] = [0, 2, 4].map(index => Number.parseInt(rgb.slice(index, index + 2), 16));
    const { h, s, l } = rgbToHsl(r, g, b);

    if (s < 0.18 && l > 0.7) return "Beige claro";
    if (s < 0.18 && l < 0.35) return "Marrón oscuro";
    if (h >= 330 || h < 20) return "Terracota";
    if (h >= 20 && h < 50) return "Marrón cálido";
    if (h >= 50 && h < 90) return "Mostaza / verde oliva";
    if (h >= 90 && h < 160) return "Verde natural";
    if (h >= 160 && h < 220) return "Azul / verde frío";
    if (h >= 220 && h < 290) return "Morado / lavanda";
    return "Rosa / rubor";
  };

  const updateSizeSummary = () => {
    const enteredMeasures = readEnteredSizeMeasures();

    sizeSummaryMeasures.replaceChildren(...enteredMeasures.map(({ label, value }) => {
      const item = document.createElement("li");
      item.textContent = `${label}: ${new Intl.NumberFormat("es-CL", {
        maximumFractionDigits: 1,
      }).format(value)} cm`;
      return item;
    }));
    sizeSummarySizes.replaceChildren();

    if (!enteredMeasures.length) {
      sizeSummaryStatus.textContent = "Completa tus medidas para consultar tallas compatibles o cercanas.";
      return;
    }

    const recommendation = getParisSizeFitContext(enteredMeasures).recommendation;
    if (!recommendation.sizes.length) {
      sizeSummaryStatus.textContent = "No se pudieron estimar tallas con estas medidas.";
      return;
    }

    sizeSummaryStatus.textContent = recommendation.exactMatch
      ? "Tallas compatibles con las medidas ingresadas:"
      : "Tallas más cercanas; tus medidas no coinciden todas con un mismo rango:";
    recommendation.sizes.forEach(sizeData => {
      const size = document.createElement("span");
      size.className = "wizard-summary-size";
      size.textContent = [
        sizeData.dataset.sizeLabel,
        sizeData.dataset.sizeEu && `EU ${sizeData.dataset.sizeEu}`,
        sizeData.dataset.sizeUs && `EE. UU. ${sizeData.dataset.sizeUs}`,
      ].filter(Boolean).join(" · ");
      sizeSummarySizes.append(size);
    });
  };

  const clearFollowingWizardData = step => {
    if (!changedWizardSteps.has(step)) return;
    if (step === 1) {
      wizard.querySelectorAll('[data-wizard-panel="2"] .measurement-input')
        .forEach(field => {
          field.value = "";
        });
    }
    if (step === 1 || step === 2) updateSizeSummary();
    for (const changedStep of changedWizardSteps) {
      if (changedStep >= step) changedWizardSteps.delete(changedStep);
    }
  };

  const applyAnalysis = palette => {
    currentPalette = palette;
    const average = palette.reduce((sum, item) => {
      const [r, g, b] = item.rgb;
      const { h, s, l } = rgbToHsl(r, g, b);
      sum.h += h;
      sum.s += s;
      sum.l += l;
      return sum;
    }, { h: 0, s: 0, l: 0 });

    const averageH = average.h / palette.length;
    const averageL = average.l / palette.length;
    const imageDepth = averageL < 0.32 ? "Muy profundo" : averageL < 0.5 ? "Profundo" : averageL < 0.68 ? "Medio" : "Claro";
    const undertone = averageH >= 330 || averageH < 30
      ? "Cálido"
      : averageH >= 30 && averageH < 200
        ? "Neutro"
        : "Frío";

    paletteSummaryStatus.textContent = `Subtono ${undertone.toLowerCase()} · profundidad ${imageDepth.toLowerCase()}. La iluminación, el fondo y la ropa pueden influir en el resultado.`;
    paletteSummaryColors.replaceChildren(...palette.map(item => {
      const color = document.createElement("span");
      const swatch = document.createElement("span");
      const label = document.createElement("span");
      const name = colorNameFromHex(item.hex);
      color.className = "wizard-summary-color";
      swatch.className = "wizard-summary-color-swatch";
      swatch.style.backgroundColor = item.hex;
      label.textContent = name;
      color.append(swatch, label);
      return color;
    }));
    try {
      sessionStorage.setItem(paletteStorageKey, JSON.stringify(palette));
    } catch (error) {
      console.error("No se pudo conservar la paleta durante la sesión.", error);
    }
    window.dispatchEvent(new CustomEvent("matices:palette-updated", {
      detail: { palette },
    }));
  };

  const isValidCalcePalette = palette => (
    Array.isArray(palette)
    && palette.length > 0
    && palette.every(item => (
      typeof item?.hex === "string"
      && /^#[\da-f]{6}$/i.test(item.hex)
      && Array.isArray(item.rgb)
      && item.rgb.length === 3
      && item.rgb.every(value => (
        Number.isFinite(value) && value >= 0 && value <= 255
      ))
    ))
  );
  const getCalcePhotosAccount = async () => {
    await window.calceAuthStateReady;
    const client = window.calceSupabaseClient;
    if (!window.calceAuthenticated || !client) return null;
    const { data, error } = await client.auth.getUser();
    if (error) throw error;
    if (!data.user?.id) return null;
    return { client, user: data.user };
  };
  const formatSavedMeasure = value => (
    value === null
      ? "Sin ingresar"
      : `${new Intl.NumberFormat("es-CL", { maximumFractionDigits: 1 }).format(value)} cm`
  );
  const renderSavedCalcePhotoTooltip = photo => {
    const image = document.createElement("img");
    image.src = photo.signedUrl;
    image.alt = `Foto guardada: ${photo.photo_name}`;
    image.loading = "lazy";

    const details = document.createElement("div");
    details.className = "calce-saved-photo-tooltip-details";
    const title = document.createElement("strong");
    title.textContent = photo.photo_name;
    const measures = document.createElement("p");
    measures.textContent = [
      `Busto: ${formatSavedMeasure(photo.bust)}`,
      `Cintura: ${formatSavedMeasure(photo.waist)}`,
      `Cadera: ${formatSavedMeasure(photo.hip)}`,
    ].join(" · ");

    const colorsTitle = document.createElement("strong");
    colorsTitle.textContent = "Colores recomendados";
    const colors = document.createElement("div");
    colors.className = "calce-saved-photo-colors";
    photo.color_palette.forEach(color => {
      const colorItem = document.createElement("span");
      colorItem.className = "calce-saved-photo-color-item";
      const swatch = document.createElement("span");
      swatch.className = "calce-saved-photo-color";
      swatch.style.setProperty("--saved-color", color.hex);
      swatch.setAttribute("aria-hidden", "true");
      const name = document.createElement("span");
      name.textContent = `${colorNameFromHex(color.hex)} ${color.hex}`;
      colorItem.append(swatch, name);
      colors.append(colorItem);
    });

    details.append(title, measures, colorsTitle, colors);
    return [image, details];
  };
  const savedCalcePhotoPickers = new Map();
  const hideSavedCalcePhotoTooltip = select => {
    const picker = savedCalcePhotoPickers.get(select);
    if (!picker) return;
    picker.tooltip.hidden = true;
    picker.selector.removeAttribute("data-tooltip-visible");
  };
  const showSavedCalcePhotoTooltip = (select, photoId, target) => {
    const picker = savedCalcePhotoPickers.get(select);
    const photo = savedCalcePhotos.find(item => item.id === photoId);
    if (!picker || !photo) {
      hideSavedCalcePhotoTooltip(select);
      return;
    }

    picker.tooltip.replaceChildren(...renderSavedCalcePhotoTooltip(photo));
    picker.tooltip.hidden = false;
    picker.selector.dataset.tooltipVisible = "true";
    const targetRect = target.getBoundingClientRect();
    const tooltipRect = picker.tooltip.getBoundingClientRect();
    const margin = 12;
    const tooltipWidth = tooltipRect.width || Math.min(390, window.innerWidth - margin * 2);
    const tooltipHeight = tooltipRect.height || 180;
    let left = targetRect.right + margin;
    if (left + tooltipWidth > window.innerWidth - margin) {
      left = targetRect.left - tooltipWidth - margin;
    }
    left = Math.max(
      margin,
      Math.min(left, window.innerWidth - tooltipWidth - margin),
    );
    const top = Math.max(
      margin,
      Math.min(targetRect.top, window.innerHeight - tooltipHeight - margin),
    );
    picker.tooltip.style.left = `${left}px`;
    picker.tooltip.style.top = `${top}px`;
  };
  const closeSavedCalcePhotoPicker = picker => {
    picker.menu.hidden = true;
    picker.trigger.setAttribute("aria-expanded", "false");
    hideSavedCalcePhotoTooltip(picker.select);
  };
  const syncSavedCalcePhotoPicker = select => {
    const picker = savedCalcePhotoPickers.get(select);
    if (!picker) return;
    const selectedOption = select.selectedOptions[0] || select.options[0];
    picker.triggerLabel.textContent = selectedOption?.textContent
      || "Selecciona datos guardados";
    picker.trigger.disabled = select.disabled;
    picker.options.forEach(option => {
      option.setAttribute(
        "aria-selected",
        String(option.dataset.value === select.value),
      );
    });
  };
  const renderSavedCalcePhotoPickerOptions = select => {
    const picker = savedCalcePhotoPickers.get(select);
    if (!picker) return;
    const options = Array.from(select.options).map(option => {
      const optionButton = document.createElement("button");
      optionButton.type = "button";
      optionButton.className = "calce-saved-photo-picker-option";
      optionButton.setAttribute("role", "option");
      optionButton.setAttribute("aria-selected", String(option.value === select.value));
      optionButton.setAttribute("aria-describedby", picker.tooltip.id);
      optionButton.tabIndex = -1;
      optionButton.dataset.value = option.value;
      optionButton.textContent = option.textContent || "";
      return optionButton;
    });
    picker.menu.replaceChildren(...options);
    picker.options = options;
    syncSavedCalcePhotoPicker(select);
  };
  const initializeSavedCalcePhotoPicker = ({ select, tooltip }) => {
    if (!select || !tooltip) return;
    const selector = select.closest(".calce-saved-photos-selector");
    if (!selector) return;

    const pickerContainer = document.createElement("div");
    pickerContainer.className = "calce-saved-photo-picker";
    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "calce-saved-photo-picker-trigger";
    trigger.setAttribute("role", "combobox");
    trigger.setAttribute("aria-haspopup", "listbox");
    trigger.setAttribute("aria-expanded", "false");
    trigger.setAttribute("aria-controls", `${select.id}-options`);
    trigger.setAttribute("aria-label", select.getAttribute("aria-label") || "Datos guardados");
    trigger.setAttribute("aria-describedby", tooltip.id);
    const triggerLabel = document.createElement("span");
    triggerLabel.className = "calce-saved-photo-picker-trigger-label";
    const arrow = document.createElement("span");
    arrow.className = "calce-saved-photo-picker-arrow";
    arrow.setAttribute("aria-hidden", "true");
    trigger.append(triggerLabel, arrow);

    const menu = document.createElement("div");
    menu.id = `${select.id}-options`;
    menu.className = "calce-saved-photo-picker-menu";
    menu.setAttribute("role", "listbox");
    menu.setAttribute("aria-label", select.getAttribute("aria-label") || "Datos guardados");
    menu.hidden = true;
    pickerContainer.append(trigger, menu);
    select.classList.add("calce-saved-photo-native-select");
    select.hidden = true;
    select.tabIndex = -1;
    select.setAttribute("aria-hidden", "true");
    select.insertAdjacentElement("afterend", pickerContainer);

    const picker = {
      select,
      selector,
      tooltip,
      trigger,
      triggerLabel,
      menu,
      options: [],
    };
    savedCalcePhotoPickers.set(select, picker);

    const open = () => {
      if (select.disabled) return;
      menu.hidden = false;
      trigger.setAttribute("aria-expanded", "true");
      const selected = picker.options.find(option => option.dataset.value === select.value);
      (selected || picker.options[0])?.focus();
    };
    const choose = option => {
      select.value = option.dataset.value;
      select.dispatchEvent(new Event("change", { bubbles: true }));
      closeSavedCalcePhotoPicker(picker);
      trigger.focus({ preventScroll: true });
    };
    trigger.addEventListener("click", () => {
      if (menu.hidden) open();
      else closeSavedCalcePhotoPicker(picker);
    });
    trigger.addEventListener("keydown", event => {
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
      event.preventDefault();
      open();
    });
    trigger.addEventListener("pointerenter", () => {
      showSavedCalcePhotoTooltip(select, select.value, trigger);
    });
    trigger.addEventListener("pointerleave", event => {
      if (menu.contains(event.relatedTarget) || tooltip.contains(event.relatedTarget)) return;
      hideSavedCalcePhotoTooltip(select);
    });
    trigger.addEventListener("focus", () => {
      showSavedCalcePhotoTooltip(select, select.value, trigger);
    });
    trigger.addEventListener("blur", event => {
      if (menu.contains(event.relatedTarget) || tooltip.contains(event.relatedTarget)) return;
      if (selector.contains(event.relatedTarget)) hideSavedCalcePhotoTooltip(select);
      else closeSavedCalcePhotoPicker(picker);
    });
    tooltip.addEventListener("pointerleave", event => {
      if (menu.contains(event.relatedTarget) || trigger.contains(event.relatedTarget)) return;
      hideSavedCalcePhotoTooltip(select);
    });
    menu.addEventListener("pointerover", event => {
      const option = event.target.closest(".calce-saved-photo-picker-option");
      if (option && menu.contains(option)) {
        showSavedCalcePhotoTooltip(select, option.dataset.value, option);
      }
    });
    menu.addEventListener("pointerout", event => {
      const option = event.target.closest(".calce-saved-photo-picker-option");
      if (!option || menu.contains(event.relatedTarget)) return;
      if (tooltip.contains(event.relatedTarget)) return;
      hideSavedCalcePhotoTooltip(select);
    });
    menu.addEventListener("click", event => {
      const option = event.target.closest(".calce-saved-photo-picker-option");
      if (option && menu.contains(option)) choose(option);
    });
    menu.addEventListener("keydown", event => {
      const option = event.target.closest(".calce-saved-photo-picker-option");
      if (!option) return;
      const index = picker.options.indexOf(option);
      if (event.key === "Escape") {
        event.preventDefault();
        closeSavedCalcePhotoPicker(picker);
        trigger.focus();
        return;
      }
      let nextIndex = index;
      if (event.key === "ArrowDown") nextIndex = Math.min(index + 1, picker.options.length - 1);
      else if (event.key === "ArrowUp") nextIndex = Math.max(index - 1, 0);
      else if (event.key === "Home") nextIndex = 0;
      else if (event.key === "End") nextIndex = picker.options.length - 1;
      else return;
      event.preventDefault();
      picker.options[nextIndex]?.focus();
    });
    menu.addEventListener("focusin", event => {
      const option = event.target.closest(".calce-saved-photo-picker-option");
      if (option) showSavedCalcePhotoTooltip(select, option.dataset.value, option);
    });
    menu.addEventListener("focusout", event => {
      if (menu.contains(event.relatedTarget) || event.relatedTarget === trigger) return;
      if (selector.contains(event.relatedTarget)) hideSavedCalcePhotoTooltip(select);
      else closeSavedCalcePhotoPicker(picker);
    });
    document.addEventListener("pointerdown", event => {
      if (!selector.contains(event.target)) closeSavedCalcePhotoPicker(picker);
    });
    select.addEventListener("change", () => syncSavedCalcePhotoPicker(select));
    new MutationObserver(() => syncSavedCalcePhotoPicker(select)).observe(select, {
      attributes: true,
      attributeFilter: ["disabled"],
      childList: true,
    });
    renderSavedCalcePhotoPickerOptions(select);
  };
  const setSavedCalcePhotoOptions = (select, photos, placeholderText) => {
    if (!select) return;
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = placeholderText;
    select.replaceChildren(
      placeholder,
      ...photos.map(photo => {
        const option = document.createElement("option");
        option.value = photo.id;
        option.textContent = photo.photo_name;
        return option;
      }),
    );
    select.value = "";
    select.disabled = photos.length === 0;
    renderSavedCalcePhotoPickerOptions(select);
  };
  const savedCalcePhotoSelectors = [
    {
      select: savedCalcePhotosSelect,
      tooltip: savedCalcePhotoTooltip,
      status: savedCalcePhotosStatus,
    },
    {
      select: tryOnSavedCalcePhotosSelect,
      tooltip: tryOnSavedCalcePhotoTooltip,
      status: tryOnSavedCalcePhotosStatus,
    },
  ];
  savedCalcePhotoSelectors.forEach(initializeSavedCalcePhotoPicker);
  const updateSavedCalcePhotoSelectors = (
    photos,
    placeholderText,
    statusText,
  ) => {
    savedCalcePhotoSelectors.forEach(({ select, tooltip, status }) => {
      setSavedCalcePhotoOptions(select, photos, placeholderText);
      if (tooltip) {
        tooltip.replaceChildren();
        hideSavedCalcePhotoTooltip(select);
      }
      if (status) status.textContent = statusText;
    });
  };
  const normalizeCalcePhotoName = name => name.trim().toLowerCase();
  let savedCalcePhotosUserId = null;
  const renderSavedCalceProfiles = () => {
    if (!savedCalceProfilesStatus || !savedCalceProfilesList) return;
    savedCalceProfilesList.replaceChildren();
    if (!savedCalcePhotosUserId) {
      const currentStatus = savedCalcePhotosStatus?.textContent || "";
      savedCalceProfilesStatus.textContent = currentStatus.includes(
        "No se pudieron cargar",
      )
        ? currentStatus
        : "Inicia sesión para ver tus perfiles guardados.";
      return;
    }
    if (!savedCalcePhotos.length) {
      savedCalceProfilesStatus.textContent = "No tienes perfiles guardados.";
      return;
    }

    savedCalceProfilesStatus.textContent = savedCalcePhotos.length === 1
      ? "Tienes 1 perfil guardado."
      : `Tienes ${savedCalcePhotos.length} perfiles guardados.`;
    savedCalcePhotos.forEach(photo => {
      const card = document.createElement("article");
      card.className = "saved-calce-profile-card";
      const [image, details] = renderSavedCalcePhotoTooltip(photo);
      image.className = "saved-calce-profile-photo";
      card.append(image, details);
      savedCalceProfilesList.append(card);
    });
  };
  const loadSavedCalcePhotos = (refreshAfterCurrent = false) => {
    if (!savedCalcePhotosSelect || !savedCalcePhotosStatus) {
      return Promise.resolve();
    }
    if (savedCalcePhotosLoadPromise) {
      return refreshAfterCurrent
        ? savedCalcePhotosLoadPromise.then(() => loadSavedCalcePhotos())
        : savedCalcePhotosLoadPromise;
    }

    const request = (async () => {
      updateSavedCalcePhotoSelectors(
        [],
        "Cargando tus datos guardados…",
        "Cargando tus fotos guardadas…",
      );
      if (savedCalceProfilesDialog?.open) {
        savedCalceProfilesList?.replaceChildren();
        if (savedCalceProfilesStatus) {
          savedCalceProfilesStatus.textContent = "Cargando tus perfiles guardados…";
        }
      }
      try {
        const account = await getCalcePhotosAccount();
        if (!account) {
          savedCalcePhotos = [];
          savedCalcePhotosUserId = null;
          updateSavedCalcePhotoSelectors(
            [],
            "Inicia sesión para ver los datos guardados.",
            "Inicia sesión para ver tus fotos guardadas.",
          );
          renderSavedCalceProfiles();
          return;
        }

        const { data, error } = await account.client
          .from("user_calce_photos")
          .select("id, photo_name, photo_path, bust, waist, hip, color_palette, created_at")
          .eq("user_id", account.user.id)
          .order("created_at", { ascending: false });
        if (error) throw error;
        if (!Array.isArray(data)) {
          throw new Error("Supabase devolvió una lista de fotos inválida.");
        }

        const photos = [];
        for (const record of data) {
          if (
            typeof record?.id !== "string"
            || typeof record.photo_name !== "string"
            || typeof record.photo_path !== "string"
            || !record.photo_path.startsWith(
              `${account.user.id}/calce-photos/`,
            )
            || !isValidCalcePalette(record.color_palette)
          ) {
            throw new Error("Supabase devolvió datos de foto inválidos.");
          }
          const measures = ["bust", "waist", "hip"].map(key => {
            const value = record[key];
            if (value === null) return null;
            const number = Number(value);
            if (!Number.isFinite(number)) {
              throw new Error("Una foto guardada contiene medidas inválidas.");
            }
            return number;
          });
          const { data: signedPhoto, error: signedPhotoError } = await account.client
            .storage
            .from(calcePhotoBucket)
            .createSignedUrl(record.photo_path, 3600);
          if (signedPhotoError) throw signedPhotoError;
          if (typeof signedPhoto?.signedUrl !== "string") {
            throw new Error("No se pudo crear el enlace privado de una foto.");
          }
          photos.push({
            id: record.id,
            photo_name: record.photo_name,
            photo_path: record.photo_path,
            bust: measures[0],
            waist: measures[1],
            hip: measures[2],
            color_palette: record.color_palette,
            signedUrl: signedPhoto.signedUrl,
          });
        }

        const { data: currentUser, error: currentUserError } =
          await account.client.auth.getUser();
        if (currentUserError) throw currentUserError;
        if (currentUser.user?.id !== account.user.id) return;

        savedCalcePhotos = photos;
        savedCalcePhotosUserId = account.user.id;
        updateSavedCalcePhotoSelectors(
          photos,
          photos.length
            ? "Selecciona datos guardados"
            : "No tienes datos guardados",
          photos.length
          ? "Selecciona un nombre para cargar la foto, las medidas y la paleta."
          : "Puedes guardar datos nuevos desde Resumen.",
        );
        renderSavedCalceProfiles();
      } catch (error) {
        savedCalcePhotos = [];
        savedCalcePhotosUserId = null;
        updateSavedCalcePhotoSelectors(
          [],
          "No se pudieron cargar los datos guardados.",
          "No se pudieron cargar los datos guardados. Inténtalo nuevamente más tarde.",
        );
        renderSavedCalceProfiles();
        console.error("No se pudieron cargar las fotos guardadas de Tu Calce.", error);
      }
    })();
    const trackedRequest = request.finally(() => {
      if (savedCalcePhotosLoadPromise === trackedRequest) {
        savedCalcePhotosLoadPromise = null;
      }
    });
    savedCalcePhotosLoadPromise = trackedRequest;
    return trackedRequest;
  };
  profileSavedProfilesButton?.addEventListener("click", async () => {
    profileMenu?.removeAttribute("open");
    savedCalceProfilesList?.replaceChildren();
    if (savedCalceProfilesStatus) {
      savedCalceProfilesStatus.textContent = "Cargando tus perfiles guardados…";
    }
    savedCalceProfilesDialog?.showModal();
    await loadSavedCalcePhotos();
    renderSavedCalceProfiles();
  });
  savedCalceProfilesCloseButton?.addEventListener("click", () => {
    savedCalceProfilesDialog?.close();
  });
  savedCalceProfilesDialog?.addEventListener("click", event => {
    if (event.target === savedCalceProfilesDialog) {
      savedCalceProfilesDialog.close();
    }
  });
  const saveNamedCalcePhoto = async () => {
    const photoName = calcePhotoNameInput?.value.trim() || "";
    if (!photoName || Array.from(photoName).length > 80) {
      throw new Error("Escribe un nombre de hasta 80 caracteres.");
    }
    if (!(selectedPhoto instanceof Blob) || !selectedPhoto.type.startsWith("image/")) {
      throw new Error("Selecciona una foto antes de guardarla.");
    }
    if (selectedPhoto.size > maxRememberedPhotoSize) {
      throw new Error("La foto debe tener un tamaño máximo de 10 MB.");
    }
    if (!isValidCalcePalette(currentPalette)) {
      throw new Error("Analiza la foto para guardar sus colores recomendados.");
    }
    const account = await getCalcePhotosAccount();
    if (!account) {
      throw new Error("Inicia sesión para guardar fotos en tu cuenta.");
    }
    const { data: existingPhotos, error: existingPhotosError } =
      await account.client
        .from("user_calce_photos")
        .select("photo_name")
        .eq("user_id", account.user.id);
    if (existingPhotosError) throw existingPhotosError;
    if (!Array.isArray(existingPhotos)) {
      throw new Error("No se pudieron verificar los nombres guardados.");
    }
    const normalizedPhotoName = normalizeCalcePhotoName(photoName);
    if (existingPhotos.some(photo => (
      typeof photo?.photo_name === "string"
      && normalizeCalcePhotoName(photo.photo_name) === normalizedPhotoName
    ))) {
      throw new Error("Ya existe un dato guardado con ese nombre. Elige otro.");
    }
    const measures = Object.fromEntries(["bust", "waist", "hip"].map(key => {
      const field = wizardForm?.querySelector(`.measurement-input[name="${key}"]`);
      if (!field?.value.trim()) return [key, null];
      const value = Number(field.value);
      if (!Number.isFinite(value) || !field.checkValidity()) {
        throw new Error("Revisa las medidas antes de guardar la foto.");
      }
      return [key, value];
    }));
    const photoPath = (
      `${account.user.id}/calce-photos/${window.crypto.randomUUID()}`
    );
    const { error: uploadError } = await account.client.storage
      .from(calcePhotoBucket)
      .upload(photoPath, selectedPhoto, {
        cacheControl: "3600",
        contentType: selectedPhoto.type,
        upsert: false,
      });
    if (uploadError) throw uploadError;

    try {
      const { data: currentUser, error: currentUserError } =
        await account.client.auth.getUser();
      if (currentUserError) throw currentUserError;
      if (currentUser.user?.id !== account.user.id) {
        throw new Error("La sesión cambió antes de guardar la foto.");
      }
      const { error } = await account.client.from("user_calce_photos").insert({
        user_id: account.user.id,
        photo_name: photoName,
        photo_path: photoPath,
        bust: measures.bust,
        waist: measures.waist,
        hip: measures.hip,
        color_palette: currentPalette,
      });
      if (error) throw error;
    } catch (error) {
      try {
        const { error: cleanupError } = await account.client.storage
          .from(calcePhotoBucket)
          .remove([photoPath]);
        if (cleanupError) throw cleanupError;
      } catch (cleanupError) {
        console.error("No se pudo limpiar la foto que no se registró.", cleanupError);
        throw new Error(
          `${error.message} Además, no se pudo eliminar el archivo subido: ${cleanupError.message}`,
        );
      }
      if (error?.code === "23505") {
        throw new Error("Ya existe un dato guardado con ese nombre. Elige otro.");
      }
      throw error;
    }

    calcePhotoSaveStatus.textContent = "Foto guardada en tu cuenta.";
    await loadSavedCalcePhotos(true);
  };
  openCalceSaveDialogButton?.addEventListener("click", () => {
    resetCalcePhotoSaveForm();
    calceSaveDialog?.showModal();
    calcePhotoNameInput?.focus();
  });
  wizard.querySelector("[data-calce-save-close]")
    ?.addEventListener("click", () => calceSaveDialog?.close());
  wizard.querySelector("[data-calce-save-cancel]")
    ?.addEventListener("click", () => calceSaveDialog?.close());
  calceSaveDialog?.addEventListener("click", event => {
    if (event.target === calceSaveDialog) calceSaveDialog.close();
  });
  calceSaveForm?.addEventListener("submit", async event => {
    event.preventDefault();
    if (saveCalcePhotoButton.disabled) return;
    saveCalcePhotoButton.disabled = true;
    if (calcePhotoSaveStatus) {
      calcePhotoSaveStatus.textContent = "Guardando datos…";
    }
    try {
      await saveNamedCalcePhoto();
      calcePhotoSaveSucceeded = true;
      if (calcePhotoSaveStatus) {
        calcePhotoSaveStatus.textContent = "Datos guardados correctamente.";
      }
    } catch (error) {
      if (calcePhotoSaveStatus) {
        calcePhotoSaveStatus.textContent =
          `No se pudieron guardar los datos: ${error.message}`;
      }
      console.error("No se pudieron guardar los datos de Tu Calce.", error);
    } finally {
      if (!calcePhotoSaveSucceeded) {
        saveCalcePhotoButton.disabled = false;
      }
    }
  });
  calcePhotoNameInput?.addEventListener("input", () => {
    if (calcePhotoSaveStatus) calcePhotoSaveStatus.textContent = "";
  });
  savedCalcePhotosSelect?.addEventListener("change", async () => {
    const photo = savedCalcePhotos.find(
      item => item.id === savedCalcePhotosSelect.value,
    );
    if (!photo) {
      savedCalcePhotoTooltip.replaceChildren();
      hideSavedCalcePhotoTooltip(savedCalcePhotosSelect);
      if (tryOnSavedCalcePhotosSelect) {
        tryOnSavedCalcePhotosSelect.value = "";
        syncSavedCalcePhotoPicker(tryOnSavedCalcePhotosSelect);
        if (tryOnSavedCalcePhotoTooltip) {
          tryOnSavedCalcePhotoTooltip.replaceChildren();
          hideSavedCalcePhotoTooltip(tryOnSavedCalcePhotosSelect);
        }
      }
      return;
    }

    savedCalcePhotoTooltip.replaceChildren(
      ...renderSavedCalcePhotoTooltip(photo),
    );
    savedCalcePhotoTooltip.hidden = false;
    savedCalcePhotosSelect.disabled = true;
    savedCalcePhotosStatus.textContent = `Cargando “${photo.photo_name}”…`;
    if (tryOnSavedCalcePhotosSelect) {
      tryOnSavedCalcePhotosSelect.value = photo.id;
      tryOnSavedCalcePhotosSelect.disabled = true;
      syncSavedCalcePhotoPicker(tryOnSavedCalcePhotosSelect);
    }
    if (tryOnSavedCalcePhotoTooltip) {
      tryOnSavedCalcePhotoTooltip.replaceChildren(
        ...renderSavedCalcePhotoTooltip(photo),
      );
      tryOnSavedCalcePhotoTooltip.hidden = false;
    }
    if (tryOnSavedCalcePhotosStatus) {
      tryOnSavedCalcePhotosStatus.textContent =
        `Cargando “${photo.photo_name}”…`;
    }
    try {
      const account = await getCalcePhotosAccount();
      if (!account || account.user.id !== savedCalcePhotosUserId) {
        throw new Error("Inicia sesión para usar tus fotos guardadas.");
      }
      const { data: photoBlob, error } = await account.client.storage
        .from(calcePhotoBucket)
        .download(photo.photo_path);
      if (error) throw error;
      if (!(photoBlob instanceof Blob)) {
        throw new Error("El archivo guardado no es una imagen válida.");
      }

      const file = new File([photoBlob], `tu-calce-${photo.id}`, {
        type: photoBlob.type || "image/jpeg",
        lastModified: Date.now(),
      });
      showSelectedPhoto(file, true, false, true);
      resetCalcePhotoSaveForm();
      ["bust", "waist", "hip"].forEach(key => {
        const field = wizardForm?.querySelector(`.measurement-input[name="${key}"]`);
        if (field) {
          field.value = photo[key] === null ? "" : String(photo[key]);
          field.dispatchEvent(new Event("input", { bubbles: true }));
        }
      });
      applyAnalysis(photo.color_palette);
      changedWizardSteps.delete(1);
      changedWizardSteps.delete(2);
      savedCalcePhotosStatus.textContent = "";
      if (tryOnSavedCalcePhotosStatus) {
        tryOnSavedCalcePhotosStatus.textContent = "";
      }
    } catch (error) {
      savedCalcePhotosSelect.value = "";
      syncSavedCalcePhotoPicker(savedCalcePhotosSelect);
      hideSavedCalcePhotoTooltip(savedCalcePhotosSelect);
      savedCalcePhotosStatus.textContent =
        `No se pudo cargar “${photo.photo_name}”: ${error.message}`;
      if (tryOnSavedCalcePhotosSelect) {
        tryOnSavedCalcePhotosSelect.value = "";
        syncSavedCalcePhotoPicker(tryOnSavedCalcePhotosSelect);
      }
      if (tryOnSavedCalcePhotoTooltip) {
        tryOnSavedCalcePhotoTooltip.replaceChildren();
        hideSavedCalcePhotoTooltip(tryOnSavedCalcePhotosSelect);
      }
      if (tryOnSavedCalcePhotosStatus) {
        tryOnSavedCalcePhotosStatus.textContent =
          `No se pudo cargar “${photo.photo_name}”: ${error.message}`;
      }
      console.error("No se pudo cargar una foto guardada de Tu Calce.", error);
    } finally {
      savedCalcePhotosSelect.disabled = false;
      if (tryOnSavedCalcePhotosSelect) {
        tryOnSavedCalcePhotosSelect.disabled = savedCalcePhotos.length === 0;
      }
    }
  });
  tryOnSavedCalcePhotosSelect?.addEventListener("change", () => {
    if (!savedCalcePhotosSelect) return;
    if (savedCalcePhotos.some(photo => photo.id === tryOnSavedCalcePhotosSelect.value)) {
      tryOnPhotoSelectionMade = true;
    }
    savedCalcePhotosSelect.value = tryOnSavedCalcePhotosSelect.value;
    savedCalcePhotosSelect.dispatchEvent(
      new Event("change", { bubbles: true }),
    );
  });
  window.addEventListener("calce:protected-page-visible", event => {
    if (["home", "try-on"].includes(event.detail?.view)) {
      void loadSavedCalcePhotos(true);
    }
  });
  window.addEventListener("matices:clear-account-data", () => {
    savedCalcePhotos = [];
    savedCalcePhotosUserId = null;
    savedCalceProfilesDialog?.close();
    savedCalceProfilesList?.replaceChildren();
    if (savedCalceProfilesStatus) {
      savedCalceProfilesStatus.textContent =
        "Inicia sesión para ver tus perfiles guardados.";
    }
    updateSavedCalcePhotoSelectors(
      [],
      "Inicia sesión para ver los datos guardados.",
      "Inicia sesión para ver tus fotos guardadas.",
    );
  });

  const analyzeSelectedImage = () => new Promise(resolve => {
    const file = selectedPhoto;
    if (!file || !file.type.startsWith("image/")) {
      setStatus("Sube una foto para analizar tu paleta.");
      resolve(false);
      return;
    }

    const image = new Image();
    image.decoding = "async";
    const reader = new FileReader();

    reader.onload = () => {
      setStatus("Analizando tonos y profundidad...");
      image.onload = () => {
        try {
          const canvas = document.createElement("canvas");
          const maxDimension = 220;
          const scale = Math.min(maxDimension / image.width, maxDimension / image.height, 1);
          canvas.width = Math.max(1, Math.round(image.width * scale));
          canvas.height = Math.max(1, Math.round(image.height * scale));
          const context = canvas.getContext("2d");
          if (!context) throw new Error("No se pudo preparar el análisis de la foto.");
          context.drawImage(image, 0, 0, canvas.width, canvas.height);

          const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
          const buckets = new Map();

          for (let i = 0; i < data.length; i += 4) {
            const alpha = data[i + 3];
            if (alpha < 180) continue;
            const r = data[i];
            const g = data[i + 1];
            const b = data[i + 2];
            const luminance = (r * 0.299) + (g * 0.587) + (b * 0.114);
            if (luminance < 20 || luminance > 245) continue;
            const key = `${Math.round(r / 24) * 24}-${Math.round(g / 24) * 24}-${Math.round(b / 24) * 24}`;
            buckets.set(key, (buckets.get(key) || 0) + 1);
          }

          const palette = [...buckets.entries()]
            .sort((a, b) => b[1] - a[1])
            .slice(0, 5)
            .map(([key, count]) => {
              const [r, g, b] = key.split("-").map(Number);
              return { rgb: [r, g, b], hex: `#${rgbToHex(r, g, b)}`, count };
            });

          if (!palette.length) {
            setStatus("No se pudo detectar una paleta clara. Prueba con otra imagen.");
            resolve(false);
            return;
          }

          applyAnalysis(palette);
          setStatus("");
          resolve(true);
        } catch (error) {
          setStatus("No se pudo analizar la foto. Intenta con otra imagen.");
          console.error("No se pudo analizar la foto.", error);
          resolve(false);
        }
      };
      image.onerror = () => {
        setStatus("No se pudo abrir la foto. Selecciona otra imagen.");
        resolve(false);
      };
      image.src = reader.result;
    };
    reader.onerror = () => {
      setStatus("No se pudo leer la foto. Intenta seleccionarla nuevamente.");
      resolve(false);
    };
    reader.readAsDataURL(file);
  });

  fileInput?.addEventListener("change", () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    stopCamera();
    showSelectedPhoto(file);
  });
  let photoDragDepth = 0;
  const isDraggedFile = event => (
    Array.from(event.dataTransfer?.types || []).includes("Files")
  );
  const clearPhotoDragState = () => {
    photoDragDepth = 0;
    photoDropZone?.classList.remove("is-drag-over");
  };
  photoDropZone?.addEventListener("dragenter", event => {
    if (!isDraggedFile(event)) return;
    event.preventDefault();
    photoDragDepth += 1;
    photoDropZone.classList.add("is-drag-over");
  });
  photoDropZone?.addEventListener("dragover", event => {
    if (!isDraggedFile(event)) return;
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
  });
  photoDropZone?.addEventListener("dragleave", event => {
    if (!isDraggedFile(event)) return;
    photoDragDepth = Math.max(0, photoDragDepth - 1);
    if (photoDragDepth === 0) {
      photoDropZone.classList.remove("is-drag-over");
    }
  });
  photoDropZone?.addEventListener("drop", event => {
    if (!isDraggedFile(event)) return;
    event.preventDefault();
    clearPhotoDragState();
    const file = Array.from(event.dataTransfer?.files || [])
      .find(candidate => candidate.type.startsWith("image/"));
    if (!file) {
      setStatus("Arrastra un archivo de imagen válido.");
      return;
    }
    stopCamera();
    if (fileInput) fileInput.value = "";
    showSelectedPhoto(file);
  });
  const handleTryOnPhotoSelection = event => {
    const file = event.currentTarget.files?.[0];
    if (!file) return;
    event.currentTarget.value = "";
    if (tryOnGalleryPhotoInput) tryOnGalleryPhotoInput.value = "";
    if (fileInput) fileInput.value = "";
    stopTryOnCamera();
    tryOnPhotoSelectionMade = true;
    showSelectedPhoto(file, true, true, false);
  };
  tryOnGalleryPhotoInput?.addEventListener("change", handleTryOnPhotoSelection);
  tryOnCameraOpenButton?.addEventListener("click", async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      tryOnStatus.textContent =
        "La cámara requiere un navegador compatible y una conexión segura (HTTPS o localhost). Puedes elegir una foto de tu galería.";
      return;
    }

    tryOnCameraOpenButton.disabled = true;
    tryOnStatus.textContent = "Solicitando permiso para usar la cámara...";
    try {
      tryOnCameraStream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: "user" },
      });
      tryOnCameraVideo.srcObject = tryOnCameraStream;
      tryOnCameraPanel.hidden = false;
      tryOnPhotoActions.hidden = true;
      tryOnPersonEmpty.hidden = true;
      await tryOnCameraVideo.play();
      tryOnStatus.textContent = "Encuadra tu rostro y presiona Capturar foto.";
    } catch (error) {
      stopTryOnCamera();
      syncTryOnPhoto();
      if (error.name === "NotAllowedError" || error.name === "PermissionDeniedError") {
        tryOnStatus.textContent =
          "No se concedió permiso para usar la cámara. Autoriza el acceso o elige una foto de tu galería.";
      } else if (error.name === "NotFoundError" || error.name === "DevicesNotFoundError") {
        tryOnStatus.textContent =
          "No se encontró una cámara disponible. Puedes elegir una foto de tu galería.";
      } else {
        tryOnStatus.textContent =
          "No se pudo iniciar la cámara. Revisa los permisos o elige una foto de tu galería.";
        console.error("No se pudo iniciar la cámara del Probador.", error);
      }
    }
  });
  tryOnCameraCaptureButton?.addEventListener("click", () => {
    if (
      !tryOnCameraStream
      || !tryOnCameraVideo.videoWidth
      || !tryOnCameraVideo.videoHeight
    ) {
      tryOnStatus.textContent =
        "La cámara aún no está lista. Espera un momento e inténtalo nuevamente.";
      return;
    }

    const canvas = document.createElement("canvas");
    canvas.width = tryOnCameraVideo.videoWidth;
    canvas.height = tryOnCameraVideo.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) {
      tryOnStatus.textContent = "No se pudo capturar la foto. Inténtalo nuevamente.";
      return;
    }
    context.translate(canvas.width, 0);
    context.scale(-1, 1);
    context.drawImage(tryOnCameraVideo, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(blob => {
      if (!blob) {
        tryOnStatus.textContent = "No se pudo guardar la foto capturada. Inténtalo nuevamente.";
        return;
      }
      stopTryOnCamera();
      tryOnPhotoSelectionMade = true;
      showSelectedPhoto(new File([blob], "foto-probador.jpg", {
        type: "image/jpeg",
      }), true, true, false);
    }, "image/jpeg", 0.92);
  });
  tryOnCameraCancelButton?.addEventListener("click", () => {
    stopTryOnCamera();
    syncTryOnPhoto();
    tryOnStatus.textContent = "";
  });
  removePhotoButton?.addEventListener("click", removeSelectedPhoto);
  tryOnRemovePhotoButton?.addEventListener("click", dismissTryOnPhoto);
  cameraButton?.addEventListener("click", async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      setStatus("La cámara requiere un navegador compatible y una conexión segura (HTTPS o localhost). Puedes elegir una foto del dispositivo.");
      return;
    }

    cameraButton.disabled = true;
    setStatus("Solicitando permiso para usar la cámara...");
    try {
      cameraStream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: "user" },
      });
      cameraVideo.srcObject = cameraStream;
      cameraPanel.hidden = false;
      await cameraVideo.play();
      setStatus("Encuadra tu rostro y presiona Capturar foto.");
    } catch (error) {
      stopCamera();
      if (error.name === "NotAllowedError" || error.name === "PermissionDeniedError") {
        setStatus("No se concedió permiso para usar la cámara. Autoriza el acceso en el navegador o elige una foto del dispositivo.");
      } else if (error.name === "NotFoundError" || error.name === "DevicesNotFoundError") {
        setStatus("No se encontró una cámara disponible. Puedes elegir una foto del dispositivo.");
      } else {
        setStatus("No se pudo iniciar la cámara. Revisa los permisos o elige una foto del dispositivo.");
        console.error("No se pudo iniciar la cámara.", error);
      }
    }
  });

  captureButton?.addEventListener("click", () => {
    if (!cameraStream || !cameraVideo.videoWidth || !cameraVideo.videoHeight) {
      setStatus("La cámara aún no está lista. Espera un momento e inténtalo nuevamente.");
      return;
    }

    const canvas = document.createElement("canvas");
    canvas.width = cameraVideo.videoWidth;
    canvas.height = cameraVideo.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) {
      setStatus("No se pudo capturar la foto. Puedes elegir una imagen del dispositivo.");
      return;
    }
    context.translate(canvas.width, 0);
    context.scale(-1, 1);
    context.drawImage(cameraVideo, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(blob => {
      if (!blob) {
        setStatus("No se pudo guardar la foto capturada. Inténtalo nuevamente.");
        return;
      }
      stopCamera();
      showSelectedPhoto(new File([blob], "foto-camara.jpg", { type: "image/jpeg" }));
    }, "image/jpeg", 0.92);
  });

  cancelCameraButton?.addEventListener("click", () => {
    stopCamera();
    setStatus(selectedPhoto
      ? "Se conserva la foto seleccionada. Puedes usarla o elegir otra."
      : "Cámara cerrada. Puedes tomar otra foto o elegir una del dispositivo.");
  });

  nextButton?.addEventListener("click", async () => {
    nextButton.disabled = true;
    const analyzed = await analyzeSelectedImage();
    nextButton.disabled = !selectedPhoto;
    if (analyzed) {
      clearFollowingWizardData(1);
      showStep(2);
    }
  });
  wizard.querySelectorAll("[data-wizard-next]").forEach(button => {
    button.addEventListener("click", () => {
      const sourceStep = Number(
        button.closest("[data-wizard-panel]")?.dataset.wizardPanel,
      );
      clearFollowingWizardData(sourceStep);
      showStep(Number(button.dataset.wizardNext));
    });
  });
  wizard.querySelectorAll("[data-wizard-back]").forEach(button => {
    button.addEventListener("click", () => {
      const activePanel = button.closest("[data-wizard-panel]");
      showStep(Number(activePanel.dataset.wizardPanel) - 1);
    });
  });

  rememberBox?.addEventListener("change", async () => {
    if (!rememberStatus) return;
    window.dispatchEvent(new CustomEvent("matices:photo-remember-changed", {
      detail: {
        enabled: rememberBox.checked,
        file: rememberBox.checked ? selectedPhoto : null,
      },
    }));
    if (rememberBox.checked) {
      try {
        localStorage.setItem(rememberedPhotoEnabledKey, "true");
        if (selectedPhoto) {
          await persistSelectedPhoto(selectedPhoto, false);
        } else {
          rememberStatus.textContent = "La próxima foto se guardará en este navegador.";
        }
      } catch (error) {
        rememberStatus.textContent = "No se pudo activar el recuerdo de la foto.";
        console.error("No se pudo activar el recuerdo de la foto.", error);
      }
      return;
    }

    try {
      localStorage.removeItem(rememberedPhotoEnabledKey);
      await deleteRememberedPhoto();
      rememberStatus.textContent = "La foto guardada se eliminó de este navegador.";
    } catch (error) {
      rememberStatus.textContent = "No se pudo eliminar la foto guardada.";
      console.error("No se pudo desactivar el recuerdo de la foto.", error);
    }
  });

  window.addEventListener("matices:restore-photo", event => {
    const file = event.detail?.file;
    if (!(file instanceof File)) return;
    rememberBox.checked = true;
    try {
      localStorage.setItem(rememberedPhotoEnabledKey, "true");
    } catch (error) {
      rememberStatus.textContent = "Foto recuperada de tu cuenta, pero no se pudo recordar en este navegador.";
      console.error("No se pudo guardar la preferencia local de la foto.", error);
    }
    saveRememberedPhoto(file)
      .then(() => {
        showSelectedPhoto(file, false, false);
        rememberStatus.textContent = "";
      })
      .catch(error => {
        showSelectedPhoto(file, false, false);
        rememberStatus.textContent = "Foto recuperada de tu cuenta, pero no se pudo guardar en este navegador.";
        console.error("No se pudo conservar localmente la foto de la cuenta.", error);
      });
  });

  wizardForm?.querySelectorAll(".measurement-input").forEach(field => {
    field.addEventListener("input", () => {
      changedWizardSteps.add(2);
      updateSizeSummary();
    });
  });

  let preparingWizardSubmission = false;
  let resubmittingWizardForm = false;
  wizardForm?.addEventListener("submit", async event => {
    if (resubmittingWizardForm) {
      resubmittingWizardForm = false;
      if (stepInput) stepInput.value = "3";
      try {
        sessionStorage.setItem(paletteStorageKey, JSON.stringify(currentPalette));
      } catch (error) {
        console.error("No se pudo conservar la paleta durante la sesión.", error);
      }
      return;
    }

    event.preventDefault();
    if (preparingWizardSubmission) return;
    preparingWizardSubmission = true;
    const submitter = event.submitter;
    const photoSaved = await tryOnPhotoSavePromise;
    if (!photoSaved && rememberStatus) {
      rememberStatus.textContent = "La foto no se conservará al navegar al catálogo; vuelve a Inicio para probarla.";
    }
    try {
      resubmittingWizardForm = true;
      if (submitter) wizardForm.requestSubmit(submitter);
      else wizardForm.requestSubmit();
    } catch (error) {
      resubmittingWizardForm = false;
      setStatus("No se pudo continuar al catálogo. Inténtalo nuevamente.");
      console.error("No se pudo enviar el formulario del asistente.", error);
    } finally {
      preparingWizardSubmission = false;
    }
  });

  window.addEventListener("matices:restore-palette", event => {
    const palette = event.detail?.palette;
    if (Array.isArray(palette) && palette.length === 0) {
      currentPalette = [];
      paletteSummaryStatus.textContent = "Completa el análisis de la foto para ver tu paleta.";
      paletteSummaryColors.replaceChildren();
      try {
        sessionStorage.setItem(paletteStorageKey, "[]");
      } catch (error) {
        console.error("No se pudo limpiar la paleta recuperada.", error);
      }
      return;
    }
    if (
      Array.isArray(palette)
      && palette.length > 0
      && palette.every(item =>
        typeof item?.hex === "string"
        && Array.isArray(item.rgb)
        && item.rgb.length === 3
        && item.rgb.every(Number.isFinite)
      )
    ) {
      applyAnalysis(palette);
    }
  });

  if (!isFreshTuCalceEntry) {
    try {
      const storedPalette = JSON.parse(sessionStorage.getItem(paletteStorageKey) || "[]");
      if (
        Array.isArray(storedPalette)
        && storedPalette.length > 0
        && storedPalette.every(item =>
          typeof item?.hex === "string"
          && Array.isArray(item.rgb)
          && item.rgb.length === 3
          && item.rgb.every(Number.isFinite)
        )
      ) {
        applyAnalysis(storedPalette);
      }
    } catch (error) {
      console.error("No se pudo recuperar la paleta de esta sesión.", error);
    }
  }

  const requestedStep = Number(stepInput?.value);
  const initialStep = requestedStep === 2 || (requestedStep === 3 && currentPalette.length)
    ? Math.min(requestedStep, panels.length)
    : 1;
  updateSizeSummary();
  showStep(initialStep);
  if (new URLSearchParams(window.location.search).get("view") === "account") {
    showAccount();
  }
  const initialView = new URLSearchParams(window.location.search).get("view");
  const initialPhotoSessionKey = isFreshTuCalceEntry
    ? tuCalcePhotoSessionKey
    : tryOnPhotoSessionKey;
  const shouldRestoreTryOnPhoto = !isFreshTuCalceEntry && initialView !== "try-on";
  cleanExpiredTryOnPhotos()
    .then(() => (
      shouldRestoreTryOnPhoto
        ? loadTryOnPhotoForSession(initialPhotoSessionKey)
        : null
    ))
    .then(savedPhoto => {
      if (!savedPhoto?.blob) return;
      if (savedPhoto.expiresAt <= Date.now()) {
        return removeTryOnPhotoForSession(initialPhotoSessionKey);
      }
      const file = new File([savedPhoto.blob], savedPhoto.name || "foto-de-inicio", {
        type: savedPhoto.type || savedPhoto.blob.type || "image/jpeg",
        lastModified: savedPhoto.lastModified || Date.now(),
      });
      showSelectedPhoto(
        file,
        false,
        false,
        isFreshTuCalceEntry,
      );
    })
    .catch(error => {
      console.error("No se pudo recuperar la foto para el Probador.", error);
    });
  restoreRememberedPhoto();
  window.addEventListener("pagehide", () => {
    stopCamera();
    stopTryOnCamera();
  });
})();
