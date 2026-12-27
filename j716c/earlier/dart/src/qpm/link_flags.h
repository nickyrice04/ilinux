static u32 apple_dart_consumer_link_flags(const struct device_node *machine,
					  const struct device_node *consumer,
					  const struct device_node *supplier,
					  bool isp_host)
{
	u32 flags = DL_FLAG_PM_RUNTIME;

	if (isp_host)
		return flags;

	flags |= DL_FLAG_AUTOREMOVE_SUPPLIER;

	/*
	 * On J716c the decoder can fail probe before enabling runtime PM
	 * when the optional firmware is absent. Nothing then drops an
	 * initial RPM_ACTIVE reference and avd_sys stays up. As for the
	 * optional ProRes case, let the PM core activate the DART on
	 * consumer resume. The driver probes with the supplier held and
	 * uses pm_runtime_resume_and_get() before starting the firmware.
	 * Keep other consumers and other power topologies unchanged.
	 */
	if (consumer && supplier && machine &&
	    of_device_is_compatible(consumer, "apple,t6050-avd") &&
	    of_device_is_compatible(consumer, "apple,t8142-avd") &&
	    of_device_is_compatible(supplier, "apple,t6050-dart") &&
	    of_device_is_compatible(supplier, "apple,t8110-dart") &&
	    of_device_is_compatible(machine, "apple,j716c"))
		return flags;

	return flags | DL_FLAG_RPM_ACTIVE;
}

