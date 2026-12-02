-- Consistent sample data used by website + knowledge document + chatbot

INSERT INTO categories (name, description) VALUES
('Electronics', 'Smartphones, laptops, audio and wearable devices'),
('Clothing', 'Casual and formal apparel for men and women'),
('Home & Kitchen', 'Kitchen appliances and household essentials'),
('Books', 'Fiction, non-fiction and technical books')
ON CONFLICT (name) DO NOTHING;

INSERT INTO products (name, category_id, description, price, stock_quantity) VALUES
('Wireless Earbuds Pro', 1, 'Active noise-cancelling Bluetooth earbuds with 30-hour battery', 79.99, 45),
('Smartphone X12', 1, '6.7-inch AMOLED display, 128GB storage, 50MP camera', 599.00, 12),
('Laptop UltraBook 14', 1, '14-inch FHD, Intel i7, 16GB RAM, 512GB SSD', 999.00, 8),
('Smart Watch Series 5', 1, 'Fitness tracking, heart rate monitor, GPS, 7-day battery', 249.99, 5),
('Cotton T-Shirt Classic', 2, '100% premium soft cotton, available in multiple colors', 19.99, 120),
('Slim Fit Denim Jeans', 2, 'Comfort stretch denim, modern slim fit', 49.99, 35),
('Coffee Maker Deluxe', 3, 'Programmable 12-cup coffee maker with thermal carafe', 89.99, 22),
('Non-stick Frying Pan 28cm', 3, 'Ceramic non-stick coating, induction compatible', 34.99, 0),
('The Great Novel', 4, 'Bestselling contemporary fiction hardcover edition', 24.99, 60),
('Python Programming Guide', 4, 'Comprehensive hands-on guide for intermediate developers', 39.99, 15)
ON CONFLICT DO NOTHING;

-- A few sample orders (optional, useful for richer queries later)
INSERT INTO orders (customer_name, status, total_amount) VALUES
('Aarav Sharma', 'delivered', 679.00),
('Priya Patel', 'shipped', 99.98),
('Rohan Mehta', 'placed', 249.99);

INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES
(1, 2, 1, 599.00),
(1, 1, 1, 79.99),
(2, 5, 2, 19.99),
(2, 6, 1, 49.99),
(3, 4, 1, 249.99);