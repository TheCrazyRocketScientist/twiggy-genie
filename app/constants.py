DIETS = ("veg", "eggetarian", "jain", "nonveg")
VEG_TYPES = ("veg", "egg", "nonveg")
ALLERGENS = ("dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish")

HIGH_VALUE_THRESHOLD = 2000  # ₹; orders above this need a second, explicit acknowledgement
PREVIEW_TTL_SECONDS = 600
MAX_QUANTITY = 50

# Delivery localities per city, used for address coordinates (no geocoding API).
# Coordinates are approximate. "City Centre" is the centroid of the city's
# restaurants in the dataset and is the default address for eval-token users.
LOCALITIES: dict[str, dict[str, tuple[float, float]]] = {
    "Bengaluru": {
        "City Centre": (12.9680, 77.5871),
        "Koramangala": (12.9352, 77.6245),
        "Indiranagar": (12.9784, 77.6408),
        "MG Road": (12.9756, 77.6066),
        "Jayanagar": (12.9250, 77.5938),
        "HSR Layout": (12.9116, 77.6474),
    },
    "Mumbai": {
        "City Centre": (19.0590, 72.8782),
        "Bandra West": (19.0596, 72.8295),
        "Andheri West": (19.1364, 72.8296),
        "Lower Parel": (18.9980, 72.8302),
        "Powai": (19.1176, 72.9060),
        "Dadar": (19.0178, 72.8478),
    },
    "Delhi": {
        "City Centre": (28.6225, 77.2146),
        "Connaught Place": (28.6315, 77.2167),
        "Hauz Khas": (28.5494, 77.2001),
        "Karol Bagh": (28.6519, 77.1909),
        "Lajpat Nagar": (28.5677, 77.2433),
    },
    "Hyderabad": {
        "City Centre": (17.3892, 78.4804),
        "Banjara Hills": (17.4156, 78.4347),
        "Hitech City": (17.4435, 78.3772),
        "Jubilee Hills": (17.4326, 78.4071),
        "Secunderabad": (17.4399, 78.4983),
        "Charminar": (17.3616, 78.4747),
    },
    "Chennai": {
        "City Centre": (13.0689, 80.2747),
        "T. Nagar": (13.0418, 80.2341),
        "Adyar": (13.0012, 80.2565),
        "Anna Nagar": (13.0850, 80.2101),
        "Mylapore": (13.0368, 80.2676),
        "Nungambakkam": (13.0569, 80.2425),
    },
    "Pune": {
        "City Centre": (18.5116, 73.8745),
        "Koregaon Park": (18.5362, 73.8940),
        "Kothrud": (18.5074, 73.8077),
        "Viman Nagar": (18.5679, 73.9143),
        "Baner": (18.5590, 73.7868),
        "Shivajinagar": (18.5308, 73.8475),
    },
}
CITIES = tuple(LOCALITIES)
