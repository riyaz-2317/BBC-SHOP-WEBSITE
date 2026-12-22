(function () {
  "use strict";

  const storageKey = "bbc-cart";
  const validateUrl = window.BBC_CART_VALIDATE_URL;
  const whatsapp = window.BBC_WHATSAPP_NUMBER || "919701990273";
  const panel = document.querySelector("[data-order-panel]");
  const backdrop = document.querySelector("[data-order-backdrop]");
  const orderItemsContainer = document.querySelector("[data-order-items]");
  const sendButton = document.querySelector("[data-send-order]");
  const sendButtonLabel = sendButton && sendButton.querySelector("[data-send-label]");
  const orderStatus = document.querySelector("[data-order-status]");
  const customerName = document.querySelector("#order-customer-name");
  const nameError = document.querySelector("[data-order-name-error]");
  const deliveryField = document.querySelector("[data-delivery-field]");
  const deliveryArea = document.querySelector("#order-delivery-area");

  let currentSelection = [];
  let orderableItems = [];
  let lastFocusedElement = null;
  let preference = "Pickup";
  let closeTimer = null;

  function readCart() {
    try {
      const value = JSON.parse(localStorage.getItem(storageKey) || "[]");
      return Array.isArray(value) ? value.filter(function (item) {
        return item && Number.isInteger(Number(item.id)) && Number(item.id) > 0 &&
          Number.isInteger(Number(item.qty)) && Number(item.qty) > 0;
      }).map(function (item) {
        return { id: Number(item.id), qty: Math.min(999, Number(item.qty)) };
      }) : [];
    } catch (error) {
      return [];
    }
  }

  function saveCart(cart) {
    localStorage.setItem(storageKey, JSON.stringify(cart));
    updateCount();
  }

  function updateCount() {
    const count = readCart().reduce(function (sum, item) { return sum + item.qty; }, 0);
    document.querySelectorAll("[data-cart-count]").forEach(function (badge) {
      badge.textContent = String(count);
      badge.setAttribute("aria-label", count + " items in bag");
    });
  }

  function csrfToken() {
    const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  async function validate(cart) {
    const response = await fetch(validateUrl, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
      body: JSON.stringify(cart)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not check product availability.");
    if (!result || !Array.isArray(result.items)) {
      throw new Error("The shop returned an invalid availability response.");
    }
    return result.items;
  }

  function addProduct(productId, quantity) {
    const id = Number(productId);
    if (!Number.isInteger(id) || id < 1) return;
    const amount = Math.max(1, Math.min(999, Number(quantity) || 1));
    const cart = readCart();
    const existing = cart.find(function (item) { return item.id === id; });
    if (existing) existing.qty = Math.min(999, existing.qty + amount);
    else cart.push({ id: id, qty: amount });
    saveCart(cart);
    const button = document.querySelector('[data-add-to-cart][data-product-id="' + id + '"]');
    if (button) {
      const label = button.querySelector("span");
      if (label) {
        const old = label.textContent;
        label.textContent = "Added";
        window.setTimeout(function () { label.textContent = old; }, 1300);
      }
    }
  }

  document.querySelectorAll("[data-add-to-cart]").forEach(function (button) {
    button.addEventListener("click", function () {
      const quantityInput = document.querySelector("#detail-qty");
      addProduct(button.dataset.productId, quantityInput ? quantityInput.value : 1);
    });
  });

  function setText(parent, selector, text) {
    const element = parent.querySelector(selector);
    if (element) element.textContent = text;
    return element;
  }

  function createCartLine(line) {
    const template = document.querySelector("#cart-line-template");
    const node = template.content.firstElementChild.cloneNode(true);
    const image = node.querySelector("img");
    if (line.image) {
      image.src = line.image;
      image.alt = line.name;
    } else {
      node.querySelector(".cart-line-image").classList.add("image-unavailable");
      image.alt = "";
    }
    setText(node, ".cart-line-name", line.name);
    setText(node, ".cart-line-stock", line.available ? "In stock" : "Unavailable — remove from bag");
    setText(node, "[data-cart-qty]", String(line.qty));
    if (!line.available) node.classList.add("line-unavailable");

    const decrement = node.querySelector("[data-cart-dec]");
    const increment = node.querySelector("[data-cart-inc]");
    decrement.disabled = !line.available || line.qty <= 1;
    increment.disabled = !line.available || line.qty >= line.stock;
    node.querySelector("[data-cart-remove]").addEventListener("click", function () {
      mutate(line.id, "remove");
    });
    decrement.addEventListener("click", function () { mutate(line.id, "dec"); });
    increment.addEventListener("click", function () { mutate(line.id, "inc", line.stock); });
    return node;
  }

  function mutate(id, action, stock) {
    let cart = readCart();
    const item = cart.find(function (row) { return row.id === id; });
    if (action === "remove") cart = cart.filter(function (row) { return row.id !== id; });
    else if (item) {
      item.qty = action === "dec" ? item.qty - 1 : Math.min(stock, item.qty + 1);
      if (item.qty < 1) cart = cart.filter(function (row) { return row.id !== id; });
    }
    saveCart(cart);
    renderCart();
  }

  function renderCartResponse(items) {
    const content = document.querySelector("[data-cart-content]");
    const empty = document.querySelector("[data-cart-empty]");
    if (!content || !empty) return;
    content.replaceChildren();

    const orderable = items.filter(function (item) { return item.available && item.qty > 0; });
    const unavailable = items.filter(function (item) { return !item.available; });
    saveCart(orderable.map(function (item) {
      return { id: item.id, qty: item.qty };
    }).concat(unavailable.map(function (item) {
      return { id: item.id, qty: 1 };
    })));

    if (!items.length) {
      empty.hidden = false;
      content.hidden = true;
      return;
    }
    empty.hidden = true;
    content.hidden = false;

    const layout = document.createElement("div");
    layout.className = "cart-layout";
    const list = document.createElement("div");
    list.className = "cart-lines";
    items.forEach(function (item) { list.appendChild(createCartLine(item)); });
    layout.appendChild(list);

    const summary = document.createElement("aside");
    summary.className = "cart-summary";
    summary.innerHTML = '<h2>Your order</h2><p data-cart-item-count></p><p class="summary-note">Availability is checked with the shop before you send your WhatsApp message.</p><button class="button button-whatsapp order-button" type="button" data-open-order>Order via WhatsApp</button><button class="clear-cart" type="button" data-clear-cart>Clear bag</button>';
    setText(summary, "[data-cart-item-count]", orderable.length + (orderable.length === 1 ? " available item" : " available items"));
    summary.querySelector("[data-clear-cart]").addEventListener("click", function () {
      saveCart([]);
      renderCart();
    });
    const orderButton = summary.querySelector("[data-open-order]");
    orderButton.disabled = orderable.length === 0;
    if (unavailable.length) {
      const notice = document.createElement("p");
      notice.className = "cart-warning";
      notice.textContent = "Unavailable items cannot be ordered. Remove them from your bag.";
      summary.insertBefore(notice, orderButton);
    }
    layout.appendChild(summary);
    content.appendChild(layout);
  }

  async function renderCart() {
    const content = document.querySelector("[data-cart-content]");
    if (!content) return;
    const cart = readCart();
    if (!cart.length) {
      content.hidden = true;
      document.querySelector("[data-cart-empty]").hidden = false;
      return;
    }
    content.hidden = false;
    content.innerHTML = '<div class="cart-loading">Checking product availability…</div>';
    try {
      renderCartResponse(await validate(cart));
    } catch (error) {
      content.replaceChildren();
      const message = document.createElement("p");
      message.className = "cart-warning";
      message.textContent = error.message;
      content.appendChild(message);
    }
  }

  function renderOrderItems(items) {
    orderableItems = items.filter(function (item) { return item.available && item.qty > 0; });
    orderItemsContainer.replaceChildren();
    if (!orderableItems.length) {
      const empty = document.createElement("p");
      empty.className = "order-items-status";
      empty.textContent = "No items are currently available to order.";
      orderItemsContainer.appendChild(empty);
      sendButton.disabled = true;
      return;
    }
    orderableItems.forEach(function (item) {
      const row = document.createElement("div");
      row.className = "order-item";
      if (item.image) {
        const image = document.createElement("img");
        image.src = item.image;
        image.alt = "";
        image.loading = "lazy";
        row.appendChild(image);
      } else {
        const placeholder = document.createElement("span");
        placeholder.className = "order-item-image-placeholder";
        placeholder.setAttribute("aria-hidden", "true");
        row.appendChild(placeholder);
      }
      const details = document.createElement("div");
      details.className = "order-item-details";
      const name = document.createElement("strong");
      name.textContent = item.name;
      const quantity = document.createElement("span");
      quantity.textContent = "Quantity: " + item.qty;
      details.append(name, quantity);
      row.appendChild(details);
      orderItemsContainer.appendChild(row);
    });
    sendButton.disabled = false;
  }

  function setPreference(value) {
    preference = value;
    document.querySelectorAll("[data-order-preference]").forEach(function (button) {
      button.setAttribute("aria-pressed", String(button.dataset.orderPreference === value));
    });
    deliveryField.hidden = value !== "Delivery";
  }

  function setStatus(message, isError) {
    orderStatus.textContent = message;
    orderStatus.classList.toggle("is-error", Boolean(isError));
  }

  function setNameError(visible) {
    nameError.hidden = !visible;
    customerName.setAttribute("aria-invalid", String(visible));
  }

  async function openOrderPanel(trigger, selection) {
    if (!panel || !backdrop || !selection.length) return;
    window.clearTimeout(closeTimer);
    lastFocusedElement = trigger;
    currentSelection = selection.map(function (item) {
      return {
        id: Number(item.id),
        qty: Math.max(1, Math.min(999, Math.floor(Number(item.qty)) || 1))
      };
    });
    customerName.value = "";
    deliveryArea.value = "";
    setNameError(false);
    setPreference("Pickup");
    setStatus("Checking current availability…", false);
    sendButton.disabled = true;
    if (sendButtonLabel) sendButtonLabel.textContent = "Send on WhatsApp";
    orderItemsContainer.innerHTML = '<p class="order-items-status">Checking availability…</p>';
    backdrop.hidden = false;
    panel.setAttribute("aria-hidden", "false");
    document.body.classList.add("order-panel-open");
    window.requestAnimationFrame(function () {
      backdrop.classList.add("is-open");
      panel.classList.add("is-open");
      customerName.focus();
    });

    try {
      renderOrderItems(await validate(currentSelection));
      setStatus(orderableItems.length ? "" : "There are no available items to order.", !orderableItems.length);
      if (panel.classList.contains("is-open") && !panel.contains(document.activeElement)) {
        customerName.focus();
      }
    } catch (error) {
      orderItemsContainer.innerHTML = "";
      const message = document.createElement("p");
      message.className = "order-items-status";
      message.textContent = "Availability could not be checked.";
      orderItemsContainer.appendChild(message);
      setStatus(error.message, true);
    }
  }

  function closeOrderPanel() {
    if (!panel.classList.contains("is-open")) return;
    panel.classList.remove("is-open");
    backdrop.classList.remove("is-open");
    panel.setAttribute("aria-hidden", "true");
    document.body.classList.remove("order-panel-open");
    closeTimer = window.setTimeout(function () { backdrop.hidden = true; }, 260);
    if (lastFocusedElement && document.contains(lastFocusedElement)) lastFocusedElement.focus();
  }

  document.addEventListener("click", function (event) {
    const trigger = event.target.closest("[data-open-order]");
    if (!trigger) return;
    const productId = Number(trigger.dataset.productId);
    if (productId) {
      const input = document.querySelector("#detail-qty");
      const quantity = input ? Number(input.value) || 1 : 1;
      openOrderPanel(trigger, [{ id: productId, qty: quantity }]);
    } else {
      openOrderPanel(trigger, readCart());
    }
  });

  document.querySelector("[data-order-close]").addEventListener("click", closeOrderPanel);
  backdrop.addEventListener("click", function (event) {
    if (event.target === backdrop) closeOrderPanel();
  });

  document.querySelectorAll("[data-order-preference]").forEach(function (button) {
    button.addEventListener("click", function () { setPreference(button.dataset.orderPreference); });
  });

  customerName.addEventListener("input", function () {
    if (customerName.value.trim()) setNameError(false);
  });

  document.addEventListener("keydown", function (event) {
    if (!panel.classList.contains("is-open")) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closeOrderPanel();
      return;
    }
    if (event.key !== "Tab") return;
    const focusable = Array.prototype.slice.call(panel.querySelectorAll(
      'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])'
    )).filter(function (element) { return element.offsetParent !== null; });
    if (!focusable.length) {
      event.preventDefault();
      panel.focus();
    } else if (!panel.contains(document.activeElement)) {
      event.preventDefault();
      focusable[0].focus();
    } else if (event.shiftKey && document.activeElement === focusable[0]) {
      event.preventDefault();
      focusable[focusable.length - 1].focus();
    } else if (!event.shiftKey && document.activeElement === focusable[focusable.length - 1]) {
      event.preventDefault();
      focusable[0].focus();
    }
  });

  document.querySelector("[data-order-form]").addEventListener("submit", async function (event) {
    event.preventDefault();
    const name = customerName.value.trim().replace(/[\r\n]+/g, " ").slice(0, 80);
    if (!name) {
      setNameError(true);
      customerName.focus();
      return;
    }
    setNameError(false);
    sendButton.disabled = true;
    if (sendButtonLabel) sendButtonLabel.textContent = "Checking availability…";
    setStatus("", false);
    try {
      const items = await validate(currentSelection);
      renderOrderItems(items);
      if (!orderableItems.length) {
        setStatus("There are no available items to order.", true);
        return;
      }
      const area = preference === "Delivery" ? deliveryArea.value.trim().replace(/[\r\n]+/g, " ").slice(0, 180) : "";
      const lines = [
        "Hello BBC ENTERPRISES!",
        "",
        "I would like to place an order.",
        "",
        "Customer Name: " + name,
        "Preference: " + preference
      ];
      if (preference === "Delivery" && area) lines.push("Delivery Area: " + area);
      lines.push(
        "",
        "Products:",
        ...orderableItems.map(function (item, index) {
          return (index + 1) + ". " + item.name + " x " + item.qty;
        }),
        "",
        "Please confirm availability and price.",
        "",
        "Thank you!"
      );
      window.location.href = "https://wa.me/" + whatsapp + "?text=" + encodeURIComponent(lines.join("\n"));
    } catch (error) {
      setStatus(error.message, true);
      sendButton.disabled = orderableItems.length === 0;
    } finally {
      if (sendButtonLabel) sendButtonLabel.textContent = "Send on WhatsApp";
    }
  });

  updateCount();
  renderCart();
  window.addEventListener("storage", updateCount);
})();
