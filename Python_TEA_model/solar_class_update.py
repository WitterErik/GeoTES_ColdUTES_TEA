import numpy as np 

class solar_class:
    def __init__(
        self,
        location,
        mirror_type,
        nominal_DNI,
        solar_multiple,
        initial_size,
        Tmax,
        Tmin,
        land_mult,
        CSP_cost,
        nY=2,
        mirror_aperture_source="sam",
        land_area_source="sam",
        aperture_width=0.0,
        aperture_length=0.0,
        number_of_arrays=0,
        mirror_aperture=0.0,
        land_area=0.0,
    ):
        self.location = location
        self.mirror_type = mirror_type
        self.nominal_DNI = float(nominal_DNI)
        self.solar_multiple = float(solar_multiple)
        self.initial_size = float(initial_size)
        self.Tmax = float(Tmax)
        self.Tmin = float(Tmin)
        self.land_mult = float(land_mult)
        self.nY = int(nY)
        self.mirror_aperture_source = str(mirror_aperture_source).lower()
        self.land_area_source = str(land_area_source).lower()
        self.aperture_width = float(aperture_width)
        self.aperture_length = float(aperture_length)
        self.number_of_arrays = int(number_of_arrays)
        self.manual_mirror_aperture = float(mirror_aperture)
        self.manual_land_area = float(land_area)

        if self.mirror_aperture_source not in ("sam", "user"):
            raise ValueError("mirror_aperture_source must be 'sam' or 'user'")
        if self.land_area_source not in ("sam", "user"):
            raise ValueError("land_area_source must be 'sam' or 'user'")

        # pre-allocate tracking arrays
        self.DNI = np.zeros(8760)
        self.power = np.zeros(self.nY * 8760)
        self.dumped = np.zeros(self.nY * 8760)

        # pull in cost profiles from user_inputs
        self.solar_field_cost_unit = float(CSP_cost["solar_field"])
        self.land_cost_unit = float(CSP_cost["land"])
        self.foundations_cost_unit = float(CSP_cost["foundations"])
        self.balance_of_field_cost_unit = float(CSP_cost["balance_of_field"])
        self.indirect_cost_unit = float(CSP_cost["indirect_costs"])
        self.fixed_cost = float(CSP_cost["fixed_costs"])
        self.HX_cost_unit = float(CSP_cost.get("HX", CSP_cost.get("hx", 0.0)))

        # initialize empty variables that are calculated dynamically
        self.mirror_cost = 0.0
        self.land_cost = 0.0
        self.HX_cost = 0.0
        self.total_cost = 0.0

        self.nominal_eff = 0.0
        self.annual_eff = 0.0
        self.mirror_aperture = 0.0
        self.land_area = 0.0

        self.available_solar_heat = 0.0      # GWh-th
        self.solar_thermal_generated = 0.0    # GWh-th
        self.total_dumped = 0.0               # GWh-th

    def get_manual_mirror_aperture(self):
        if self.manual_mirror_aperture > 0:
            return self.manual_mirror_aperture
        if self.aperture_width <= 0 or self.aperture_length <= 0:
            raise ValueError("User mirror area requires positive aperture dimensions")
        return self.aperture_width * self.aperture_length

    def get_manual_land_area(self):
        if self.manual_land_area > 0:
            return self.manual_land_area
        if self.number_of_arrays <= 0:
            raise ValueError("User land area requires a positive array count")
        return self.mirror_aperture * self.number_of_arrays

    def get_total_mirror_aperture(self):
        if self.mirror_aperture_source == "user":
            if self.number_of_arrays <= 0:
                raise ValueError("User mirror area requires a positive array count")
            return self.mirror_aperture * self.number_of_arrays
        return self.mirror_aperture

    def CSP_annual_energy(self):
        start_hour = (self.nY - 1) * 8760
        end_hour = self.nY * 8760

        total_mirror_aperture = self.get_total_mirror_aperture()
        self.available_solar_heat = np.sum(self.DNI) * total_mirror_aperture / 1e9

        self.solar_thermal_generated = np.sum(self.power[start_hour:end_hour]) / 1000.0

        self.total_dumped = np.sum(self.dumped[start_hour:end_hour]) / 1000.0
        return self

    def calc_CSP_cost(self, PC):
        total_mirror_aperture = self.get_total_mirror_aperture()
        mirror_variable_cost = (
            self.solar_field_cost_unit
            + self.balance_of_field_cost_unit
            + self.indirect_cost_unit
        ) * total_mirror_aperture

        self.mirror_cost = mirror_variable_cost
        self.land_cost = (
            self.land_cost_unit
            + self.foundations_cost_unit
        ) * self.land_area
        self.HX_cost = self.HX_cost_unit * PC.Qin0 * 1000.0
        self.total_cost = self.fixed_cost + self.mirror_cost + self.land_cost + self.HX_cost
        return self
            