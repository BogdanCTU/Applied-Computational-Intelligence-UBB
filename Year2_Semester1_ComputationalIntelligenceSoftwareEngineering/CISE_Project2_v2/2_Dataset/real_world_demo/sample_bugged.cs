private static string NormalizePropertyName(string propertyName) {
		return Regex.Replace(propertyName, @"\[.*\]", string.Empty);
	}
