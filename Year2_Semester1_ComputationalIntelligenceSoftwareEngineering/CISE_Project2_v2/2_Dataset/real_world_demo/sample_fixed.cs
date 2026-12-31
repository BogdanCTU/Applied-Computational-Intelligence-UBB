private static string NormalizePropertyName(string propertyName) {
		return propertyName is null ? null : Regex.Replace(propertyName, @"\[.*\]", string.Empty);
	}
