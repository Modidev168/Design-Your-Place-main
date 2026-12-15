from django.db import models
from django.utils.html import format_html
from multiselectfield import MultiSelectField

# Create your models here.
ROLE_CHOICES = [
    ("admin", "Admin"),
    ("designer", "Designer"),
    ("client", "Client"),
]
class registermodel(models.Model):  # register model

    fullname = models.CharField(max_length=20)
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=200)
    # confirmpassword = models.CharField(max_length=200)
    phone = models.BigIntegerField()
    Identy_Card = models.ImageField(upload_to="identity_cards", default="")
    Role = models.CharField(max_length=10,choices=ROLE_CHOICES,default="client")

    @property
    def account_role(self):
        return {"Designer": "designer", "Client": "client"}.get(self.Role, self.Role)

    reset_otp = models.CharField(max_length=6, blank=True, null=True)
    otp_created_at = models.DateTimeField(blank=True, null=True)

    def identy_card(self):  # store a image , this fun name is same as in admin file
        if not self.Identy_Card:
            return "No image"
        return format_html('<img src="{}" alt="" width="100">', self.Identy_Card.url)

    def __str__(self):
        return self.fullname


class Packagecategory(models.Model):
    Packcatname = models.CharField(max_length=50)

    def __str__(self):
        return self.Packcatname

# add packagemodel
class packages(models.Model):

    SERVICE_CHOICES = [
        ('Color Combination', 'Color Combination'),
        ('WallPaper', 'Wall Paper'),
        ('POP Design', 'POP Design'),
        ('Wardrobe Furniture', 'Wardrobe Furniture'),
        ('Lighting Design', 'Lighting Design'),
        ('Space Planning', 'Space Planning'),
    ]

    # package_type=models.CharField(max_length=255)
    Designer_Name = models.CharField(max_length=255)
    package_design_style = models.CharField(max_length=255)
    package_type = models.ForeignKey(Packagecategory, on_delete=models.CASCADE, null=True)
    package_category = models.CharField(max_length=255)
    BhkType = models.CharField(max_length=255,null=True)
    package_price = models.FloatField()
    time_duration = models.CharField(max_length=255)
    package_desc = models.TextField()
    package_img = models.ImageField(upload_to="photos")
    ExtraServices = MultiSelectField(choices=SERVICE_CHOICES, max_length=200)
    client_id = models.ForeignKey(registermodel,on_delete=models.CASCADE,null=True,related_name='client_packages')
    Designerid = models.ForeignKey(registermodel,on_delete=models.CASCADE,null=True,related_name='designer_packages')

    def package_images(self):
        if not self.package_img:
            return "No image"
        return format_html('<img src="{}" alt="" width="100">', self.package_img.url)


    def __str__(self):
        return f'{self.Designer_Name}'


# category
class category(models.Model):
    catname = models.CharField(max_length=50)


# category
class Portfoliocategory(models.Model):
    Portcatname = models.CharField(max_length=50)

    def __str__(self):
        return self.Portcatname


# add portfolio
class portfolio(models.Model):
    Designer_Name = models.CharField(max_length=255, null=True)
    catid = models.ForeignKey(category, on_delete=models.CASCADE, null=True)
    aboutyourself = models.TextField()
    designstyle = models.ForeignKey(Portfoliocategory, on_delete=models.CASCADE, null=True)
    designerskill = models.TextField()
    experience = models.TextField()
    sampleimage = models.ImageField(upload_to="photos")
    client_id = models.ForeignKey(registermodel,on_delete=models.CASCADE,null=True,related_name='client_portfolios')
    Designerid = models.ForeignKey(registermodel,on_delete=models.CASCADE,null=True,related_name='designer_portfolios')

    def __str__(self):
        return self.Designer_Name or "Portfolio"

    def sample_design(self):
        if not self.sampleimage:
            return "No image"
        return format_html('<img src="{}" alt="" width="100">', self.sampleimage.url)

    sample_design.allow_tags = True



class booking(models.Model):
    SERVICE_CHOICES = [
        ('Color Combination', 'Color Combination'),
        ('WallPaper', 'Wall Paper'),
        ('POP Design', 'POP Design'),
        ('Wardrobe Furniture', 'Wardrobe Furniture'),
        ('Lighting Design', 'Lighting Design'),
        ('Space Planning', 'Space Planning'),
    ]

    Client_Name = models.CharField(max_length=255)
    design_style = models.CharField(max_length=255)
    package_type = models.CharField(max_length=255)
    package_category = models.CharField(max_length=255)
    quantity=models.IntegerField(null=True)
    totalamount=models.FloatField(null=True)
    date_time = models.DateTimeField()
    location = models.TextField()
    BHKType = models.CharField(max_length=255,null=True)
    propertySize = models.FloatField()
    Time_duration = models.CharField(max_length=255)
    requirement = models.TextField()
    status = models.CharField(max_length=255)
    services = MultiSelectField(choices=SERVICE_CHOICES, max_length=200)
    client_id = models.ForeignKey(registermodel,on_delete=models.CASCADE,null=True,related_name='client_bookings')
    Designerid = models.ForeignKey(registermodel,on_delete=models.CASCADE,null=True,related_name='designer_bookings')
    package_id = models.ForeignKey(packages,on_delete=models.CASCADE,null=True)

class contact(models.Model):
    name = models.CharField(max_length=255)
    email = models.EmailField()
    subject = models.TextField()
    phone_number = models.BigIntegerField()
    message = models.TextField()
    client_id = models.ForeignKey(registermodel,on_delete=models.CASCADE,null=True,related_name='client_contacts')
    Designerid = models.ForeignKey(registermodel,on_delete=models.CASCADE,null=True,related_name='designer_contacts')

    def __str__(self):
        return self.name

class review(models.Model):
    name = models.CharField(max_length=20)
    star = models.IntegerField(choices=[(i, i) for i in range(1, 6)])
    review = models.TextField()
    client_id = models.ForeignKey(registermodel,on_delete=models.CASCADE,null=True)


class Payment(models.Model):
    booking = models.ForeignKey(booking, on_delete=models.CASCADE)
    amount = models.FloatField()
    razorpay_order_id = models.CharField(max_length=100, blank=True, null=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, null=True)
    razorpay_signature = models.CharField(max_length=100, blank=True, null=True)
    status = models.CharField(max_length=20, default="Pending")
    created_at = models.DateTimeField(auto_now_add=True)


class AIRoomDesign(models.Model):
    ROOM_TYPES = [
        ("Living Room", "Living Room"),
        ("Bedroom", "Bedroom"),
        ("Kitchen", "Kitchen"),
        ("Study Room", "Study Room"),
        ("Bathroom", "Bathroom"),
        ("Office", "Office"),
        ("Dining Room", "Dining Room"),
    ]
    DESIGN_STYLES = [
        ("Modern", "Modern"),
        ("Minimalist", "Minimalist"),
        ("Luxury", "Luxury"),
        ("Scandinavian", "Scandinavian"),
        ("Industrial", "Industrial"),
        ("Traditional", "Traditional"),
    ]
    STATUS_CHOICES = [
        ("pending","Pending"),
        ("processing","Processing"),
        ("completed","Completed"),
        ("failed","Failed"),
    ]
    COLOR_THEMES = [
    ("Neutral", "Neutral"),
    ("Warm", "Warm"),
    ("Cool", "Cool"),
    ("White", "White"),
    ("Earthy", "Earthy"),
    ("Dark", "Dark"),
    ]

    LIGHTING_CHOICES = [
        ("Natural", "Natural"),
        ("Warm", "Warm"),
        ("Bright", "Bright"),
        ("Ambient", "Ambient"),
    ]

    BUDGET_CHOICES = [
        ("Budget", "Budget"),
        ("Medium", "Medium"),
        ("Premium", "Premium"),
    ]
    client = models.ForeignKey('registermodel', related_name='ai_room_designs', on_delete=models.CASCADE)
    chat_conversation = models.ForeignKey("chatbot.ChatConversation",on_delete=models.SET_NULL,null=True,blank=True,related_name="room_designs")
    original_image = models.ImageField(upload_to="ai_rooms/original/")
    room_type = models.CharField(max_length=30,choices=ROOM_TYPES)
    room_size = models.CharField(
        max_length=30,
        blank=True,
        null=True
    )
    design_style = models.CharField(max_length=30,choices=DESIGN_STYLES)
    prompt = models.TextField()
    generated_image = models.ImageField(upload_to="ai_rooms/generated/",blank=True, null=True)
    status = models.CharField(max_length=30,default="pending",choices=STATUS_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)
    color_theme = models.CharField(max_length=30,choices=COLOR_THEMES,default="Neutral")
    lighting = models.CharField(max_length=30,choices=LIGHTING_CHOICES,default="Natural")
    is_saved = models.BooleanField(default=False)
    
    budget = models.CharField(max_length=30,choices=BUDGET_CHOICES,default="Medium")
    parent_design = models.ForeignKey("self",on_delete=models.CASCADE,null=True,blank=True,related_name="versions")
    version = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"{self.client.fullname} - {self.room_type} - {self.design_style}"

class DesignVersion(models.Model):

    design = models.ForeignKey(
        AIRoomDesign,
        on_delete=models.CASCADE,
        related_name="design_versions"
    )

    version = models.PositiveIntegerField()

    room_type = models.CharField(
        max_length=100
    )

    room_size = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    design_style = models.CharField(
        max_length=100
    )

    color_theme = models.CharField(
        max_length=100
    )

    lighting = models.CharField(
        max_length=100
    )

    budget = models.CharField(
        max_length=100
    )

    design_plan = models.TextField(
        blank=True,
        null=True
    )

    generated_image = models.ImageField(
        upload_to="ai_rooms/versions/",
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-version"]

    def __str__(self):
        return f"Design {self.design.id} - Version {self.version}"
