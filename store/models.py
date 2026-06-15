from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()

class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)

    def __str__(self):
        return self.name

class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True)
    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.PositiveIntegerField(default=0)
    image = models.ImageField(upload_to='product_images/', blank=True, null=True)
    image_url = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    def price_idr(self):
        return f"Rp {int(self.price):,}".replace(',', '.')

    def short_description(self):
        return self.description[:120] + ('...' if len(self.description) > 120 else '')

    def has_image(self):
        return bool(self.image or self.image_url)

class Order(models.Model):
    STATUS_CHOICES = [
        ('processing', 'Diproses'),
        ('shipped', 'Dikirim'),
        ('delivered', 'Terkirim'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    paid = models.BooleanField(default=False)
    shipping_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='processing')

    def __str__(self):
        return f"Order #{self.id} - {self.user.username}"

    @property
    def tracking_code(self):
        return f"TRK{self.id:06d}"

    @property
    def unique_code(self):
        return int(str(self.id).zfill(3)[-3:]) if self.id else 0

    @property
    def unique_code_str(self):
        return str(self.unique_code).zfill(3)

    def get_status_steps(self):
        steps = [
            {'key': 'processing', 'label': 'Sedang diproses'},
            {'key': 'shipped', 'label': 'Sedang dikirim'},
            {'key': 'delivered', 'label': 'Terkirim'},
        ]
        for step in steps:
            step['active'] = self.status == step['key'] or (self.status == 'delivered' and step['key'] in ['processing', 'shipped']) or (self.status == 'shipped' and step['key'] == 'processing')
        return steps

class ReturnRequest(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ]

    order = models.ForeignKey(Order, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    accepted_terms = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Return #{self.id} for Order #{self.order.id}"

class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    phone_number = models.CharField(max_length=20, blank=True)
    address_line = models.TextField(blank=True)
    province = models.CharField(max_length=100, blank=True)
    regency = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Profil {self.user.username}"

class CartItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    session_key = models.CharField(max_length=40, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'product'], name='unique_user_product'),
            models.UniqueConstraint(fields=['session_key', 'product'], name='unique_session_product'),
        ]

    def total_price(self):
        return self.product.price * self.quantity
