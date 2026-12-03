import pandas as pd
import numpy as np
from scipy.optimize import minimize
import warnings
warnings.filterwarnings('ignore')

# 1. 读取数据（注意：header=2 表示把 Excel 的第 3 行作为列名）
file_path = 'Investments_数据集.xlsx' 
df = pd.read_excel(file_path, sheet_name='Monthly Panel', header=2)

# 整理列名（重新映射资产和收益率）
df = df.rename(columns={
    'Month': 'Date',
    df.columns[1]: 'SPY', 
    df.columns[2]: 'IEF', 
    df.columns[3]: 'GLD',
    df.columns[4]: 'XLE', 
    df.columns[5]: 'XLK', 
    df.columns[6]: 'XLU',
    df.columns[10]: 'RF_Monthly' # K列 月度无风险收益率
})

# 转换日期格式并去除时区（防止后面保存报错）
df['Date'] = pd.to_datetime(df['Date']).dt.tz_localize(None)
assets = ['SPY', 'IEF', 'GLD', 'XLE', 'XLK', 'XLU']

# 清理空值
df = df.dropna(subset=assets).reset_index(drop=True)

# 设定回测时间
start_date = '2013-01-01'
end_date = '2025-12-31'
backtest_df = df[(df['Date'] >= start_date) & (df['Date'] <= end_date)].copy()

# 2. 等权组合（Equal-Weight）
backtest_df['Equal_Weight_Return'] = backtest_df[assets].mean(axis=1)

# 3. 马科维茨组合（Max Sharpe Ratio, Rolling 96 Months）
window_size = 96 
markowitz_returns = []
weights_list = []

def negative_sharpe(weights, mean_returns, cov_matrix, rf):
    port_return = np.dot(weights, mean_returns)
    port_volatility = np.sqrt(np.dot(weights.T, np.dot(cov_matrix, weights)))
    if port_volatility == 0:
        return 0
    sharpe = (port_return - rf) / port_volatility
    return -sharpe

print("开始计算马科维茨滚动优化，请稍候...")
for i in range(len(backtest_df)):
    current_idx = df.index[df['Date'] == backtest_df.iloc[i]['Date']][0]
    past_data = df.iloc[current_idx - window_size : current_idx]
    
    mean_returns = past_data[assets].mean().values
    cov_matrix = past_data[assets].cov().values
    rf = past_data['RF_Monthly'].mean() 
    
    num_assets = len(assets)
    init_guess = [1. / num_assets] * num_assets
    bounds = tuple((0, 0.4) for _ in range(num_assets)) # 不允许做空，单资产上限40%
    constraints = ({'type': 'eq', 'fun': lambda x: np.sum(x) - 1}) # 权重之和等于1
    
    result = minimize(negative_sharpe, init_guess, args=(mean_returns, cov_matrix, rf),
                      method='SLSQP', bounds=bounds, constraints=constraints)
    
    optimal_weights = result.x
    weights_list.append(optimal_weights)
    
    current_month_returns = backtest_df.iloc[i][assets].values
    port_return = np.dot(optimal_weights, current_month_returns)
    markowitz_returns.append(port_return)

backtest_df['Markowitz_Return'] = markowitz_returns

weights_df = pd.DataFrame(weights_list, columns=assets, index=backtest_df['Date'])
weights_df.index.name = 'Date'

# 4. 导出结果（确保没有时区）
output_df = backtest_df[['Date', 'Equal_Weight_Return', 'Markowitz_Return']].copy()
output_df['Date'] = output_df['Date'].dt.tz_localize(None)
weights_df.index = weights_df.index.tz_localize(None)

output_df.to_excel('Task1_Portfolio_Returns.xlsx', index=False)
weights_df.to_excel('Task1_Markowitz_Weights.xlsx')

print("运行成功！已生成两个 Excel 文件：")
print("1. Task1_Portfolio_Returns.xlsx")
print("2. Task1_Markowitz_Weights.xlsx")